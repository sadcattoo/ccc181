"""MerQueueRy REST API, version 1. Every route here starts with /api/v1."""
from flask import Blueprint, current_app, request, url_for
from sqlalchemy import func
from werkzeug.exceptions import HTTPException

from models import Service, Ticket, User, db
from queries import PRIORITY_SERVICE, call_next, get_clerk, queue_position, service_named

api = Blueprint("api", __name__, url_prefix="/api/v1")


# ---------- one error format ----------

def problem(status, title, errors=None):
    """Every API error has the same shape: {"title": ..., "status": ..., "errors": {...}}."""
    body = {"title": title, "status": status}
    if errors:
        body["errors"] = errors
    return body, status


@api.errorhandler(HTTPException)
def http_error(e):
    return problem(e.code, e.name)


@api.app_errorhandler(404)
@api.app_errorhandler(405)
def routing_error(e):
    # A wrong URL or method never reaches the blueprint, so catch it app-wide
    # and answer in JSON only for API paths. Other pages keep Flask's HTML page.
    if request.path.startswith(api.url_prefix):
        return problem(e.code, e.name)
    return e


@api.errorhandler(Exception)
def server_error(e):
    db.session.rollback()
    current_app.logger.exception(e)
    return problem(500, "Something went wrong.")


# ---------- serializers: exactly which fields leave the server ----------

def service_json(s):
    return {"id": s.id, "name": s.name, "avg_minutes": s.avg_minutes}


def ticket_json(t):
    position, in_line = queue_position(t.id)
    return {
        "id": t.id,
        "label": f"{t.service.name[:1].upper()}-{t.id}",  # e.g. P-12, as on the dashboard
        "status": t.status,
        "priority_level": t.priority_level,
        "service_id": t.service_id,
        "service": t.service.name,
        "position": position,
        "in_line": in_line,
        "created_at": t.created_at.isoformat(),
        "called_at": t.called_at.isoformat() if t.called_at else None,
    }


# ---------- read endpoints ----------

@api.get("/services")
def list_services():
    stmt = db.select(Service).filter_by(active=True).order_by(Service.name)
    return [service_json(s) for s in db.session.scalars(stmt)]


# our statuses (models.py ck_tickets_status)
STATUSES = {"waiting", "called", "served", "completed", "skipped", "left"}


@api.get("/tickets")
def list_tickets():
    status = request.args.get("status", "waiting")
    if status not in STATUSES:
        return problem(400, f"Unknown status '{status}'.")
    limit = min(max(request.args.get("limit", 20, type=int), 1), 100)
    offset = max(request.args.get("offset", 0, type=int), 0)
    base = db.select(Ticket).filter_by(status=status)
    service_id = request.args.get("service_id", type=int)
    if service_id:
        base = base.filter_by(service_id=service_id)
    total = db.session.scalar(db.select(func.count()).select_from(base.subquery()))
    items = db.session.scalars(
        base.order_by(Ticket.created_at, Ticket.id).limit(limit).offset(offset)).all()
    return {"items": [ticket_json(t) for t in items],
            "total": total, "limit": limit, "offset": offset}


@api.get("/tickets/<int:ticket_id>")
def get_ticket(ticket_id):
    return ticket_json(db.get_or_404(Ticket, ticket_id))


def validate_ticket(data):
    """Collect every problem, keyed by field, so an app can show each one."""
    errors = {}
    sid = data.get("service_id")
    if not isinstance(sid, int) or isinstance(sid, bool):  # True is an int in Python
        errors["service_id"] = "Required integer."
    else:
        s = db.session.get(Service, sid)
        if s is None or not s.active:
            errors["service_id"] = "No such service."
    return errors


@api.post("/tickets")
def create_ticket():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return problem(400, "Body must be a JSON object.")
    errors = validate_ticket(data)
    if errors:
        return problem(422, "Invalid ticket.", errors)
    service = db.session.get(Service, data["service_id"])
    # same rule as the join page: the Priority service means a PWD ticket
    priority_level = "pwd" if service.name == PRIORITY_SERVICE["pwd"] else "regular"
    t = Ticket(user=User(role="customer"), service=service, priority_level=priority_level)
    db.session.add(t)
    db.session.commit()
    return ticket_json(t), 201, {"Location": url_for("api.get_ticket", ticket_id=t.id)}


# ---------- Part 8b: change status ----------

# Our state machine: which status a ticket may move to from its current one.
NEXT = {"waiting": {"called", "skipped", "left"},
        "called": {"served", "completed", "skipped", "waiting"}}


@api.patch("/tickets/<int:ticket_id>")
def update_ticket(ticket_id):
    t = db.get_or_404(Ticket, ticket_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or "status" not in data:
        return problem(422, "Invalid change.", {"status": "Required."})
    new = data["status"]
    if new not in STATUSES:
        return problem(422, "Invalid change.", {"status": f"Must be one of {sorted(STATUSES)}."})
    if new not in NEXT.get(t.status, set()):
        return problem(409, f"Cannot go from {t.status} to {new}.")
    t.status = new
    if new == "called":
        t.called_at = func.now()
    elif new == "waiting":
        t.called_at = None  # put back in line: not called any more
    db.session.commit()
    return ticket_json(t)


# ---------- Part 8c: delete, and call next ----------

@api.delete("/tickets/<int:ticket_id>")
def delete_ticket(ticket_id):
    db.session.delete(db.get_or_404(Ticket, ticket_id))
    db.session.commit()
    return "", 204


@api.post("/services/<int:service_id>/call-next")
def api_call_next(service_id):
    db.get_or_404(Service, service_id)
    t = call_next(service_id)  # the same FOR UPDATE SKIP LOCKED query as the web page
    if t is None:
        return problem(409, "No one is waiting for this service.")
    return ticket_json(t)


# ---------- Make it yours: the priority lane (plan.md 1b, MQ-01, MQ-09, MQ-10) ----------

@api.get("/priority-lane")
def priority_lane():
    """Waiting PWD tickets in serving order, optionally for one service."""
    base = db.select(Ticket).filter_by(status="waiting", priority_level="pwd")
    raw = request.args.get("service_id")
    if raw is not None:
        if not raw.isdigit():
            return problem(400, "service_id must be a whole number.")
        db.get_or_404(Service, int(raw))
        base = base.filter_by(service_id=int(raw))
    items = db.session.scalars(base.order_by(Ticket.created_at, Ticket.id).limit(100)).all()
    return {"items": [ticket_json(t) for t in items], "total": len(items)}


@api.patch("/tickets/<int:ticket_id>/priority")
def set_ticket_priority(ticket_id):
    """The clerk checked the customer's ID: set regular or PWD (moves the ticket's service)."""
    t = db.get_or_404(Ticket, ticket_id)
    data = request.get_json(silent=True)
    level = data.get("priority_level") if isinstance(data, dict) else None
    if level not in PRIORITY_SERVICE:
        return problem(422, "Invalid change.", {"priority_level": "Must be 'regular' or 'pwd'."})
    if t.status not in ("waiting", "called"):
        return problem(409, f"Ticket is already {t.status}.")
    service = service_named(PRIORITY_SERVICE[level])
    if service is None:
        return problem(409, f"There is no '{PRIORITY_SERVICE[level]}' service.")
    t.service = service
    t.priority_level = level
    t.verified_by = get_clerk().id
    t.verified_at = func.now()
    db.session.commit()
    return ticket_json(t)
