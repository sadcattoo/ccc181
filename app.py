"""CCC181 Week 2: a "Hello, Flask" starter app.

Run it with:
    flask --app app run --debug
then open http://127.0.0.1:5000
"""
import csv
import io
import os
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from flask import Flask, Response, abort, flash, redirect, render_template, request, session, url_for
from flask_migrate import Migrate
from sqlalchemy import and_, func
from sqlalchemy.exc import IntegrityError

from models import Service, Ticket, User, db
from queries import call_next as call_next_ticket
from queries import daily_summary, end_of_day, queue_position, services_today, waiting_list

load_dotenv()

app = Flask(__name__)
app.secret_key = "dev-only-change-me"
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ["DATABASE_URL"]
app.config["SQLALCHEMY_ECHO"] = os.environ.get("SQLALCHEMY_ECHO") == "1"

db.init_app(app)
migrate = Migrate(app, db)

from api import api  # noqa: E402

app.register_blueprint(api)

PH_TIME = timezone(timedelta(hours=8))


@app.template_filter("local")
def local_time(value):
    """Show a database time in Philippine time, e.g. Oct 26, 08:01 AM."""
    return value.astimezone(PH_TIME).strftime("%b %d, %I:%M %p") if value else ""


@app.template_filter("minutes_since")
def minutes_since(value):
    """Whole minutes between a database time and now."""
    if not value:
        return 0
    return int((datetime.now(timezone.utc) - value).total_seconds() // 60)


@app.cli.command("seed")
def seed():
    """Add the starting services if they are not there yet."""
    starting = [("Regular", 10), ("Priority", 10)]
    for name, minutes in starting:
        exists = db.session.scalar(db.select(Service).filter_by(name=name))
        if exists is None:
            db.session.add(Service(name=name, avg_minutes=minutes))
    db.session.commit()
    print("Services are ready.")


COUNTERS = [1, 2, 3]
CLERK = "DocG"


@app.route("/")
def index():
    tickets = db.session.scalars(
        db.select(Ticket)
        .where(Ticket.status.in_(["waiting", "called"]))
        .order_by(Ticket.created_at)).all()
    return render_template("index.html", name="Sadcattooo", tickets=tickets)


def latest_called(t):
    """The most recently called ticket for the same service as t (or None)."""
    return db.session.scalar(
        db.select(Ticket)
        .where(Ticket.service_id == t.service_id, Ticket.status == "called")
        .order_by(Ticket.id.desc())
        .limit(1))


@app.get("/queue/<int:ticket_id>")
def ticket(ticket_id):
    t = db.get_or_404(Ticket, ticket_id)
    position, in_line = queue_position(t.id)
    return render_template("ticket.html", ticket=t, service=t.service,
                           position=position, in_line=in_line,
                           now_serving=latest_called(t))


@app.post("/queue/<int:ticket_id>/leave")
def leave(ticket_id):
    t = db.get_or_404(Ticket, ticket_id)
    if t.status == "waiting":
        t.status = "left"  # soft delete: the row stays for reports
        db.session.commit()
    flash("You left the queue.", "info")
    return redirect(url_for("index"))


@app.get("/queue/<int:ticket_id>/status.json")
def ticket_status(ticket_id):
    t = db.get_or_404(Ticket, ticket_id)
    serving = latest_called(t)
    position, in_line = queue_position(t.id)
    return {"status": t.status, "position": position, "in_line": in_line,
            "now_serving": ticket_label(serving) if serving else None}


def all_services():
    return db.session.scalars(db.select(Service).order_by(Service.name)).all()


def active_services():
    stmt = db.select(Service).filter_by(active=True).order_by(Service.name)
    return db.session.scalars(stmt).all()


@app.get("/join")
def join_form():
    return render_template("join.html", services=active_services(), form={}, errors={})


@app.post("/join")
def join():
    form = request.form
    service_id = form.get("service_id", type=int)
    service = db.session.get(Service, service_id) if service_id else None
    priority_level = form.get("priority_level", "regular")

    errors = {}
    if service is None or not service.active:
        errors["service_id"] = "Choose a service."
    if priority_level not in ("regular", "pwd"):
        errors["priority_level"] = "Choose regular or PWD."

    if errors:
        flash("Please fix the highlighted fields.", "danger")
        return render_template("join.html", services=active_services(),
                               form=form, errors=errors), 400


    # service is ticket type diri
    priority_level = "pwd" if service.name == PRIORITY_SERVICE["pwd"] else "regular"

    customer = User(role="customer")
    ticket = Ticket(user=customer, service=service, priority_level=priority_level)
    db.session.add(ticket)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("Something went wrong saving your ticket. Please try again.", "danger")
        return render_template("join.html", services=active_services(),
                               form=form, errors={}), 409

    flash(f"You joined the queue. Your ticket is #{ticket.id}.", "success")
    return redirect(url_for("ticket", ticket_id=ticket.id))


def find_ticket(ticket_id):
    return db.session.get(Ticket, ticket_id)


@app.template_global()
def ticket_service(t):
    return t.service


@app.template_global()
def ticket_label(t):

    return f"{t.service.name[:1].upper()}-{t.id}"


def current_counter():
    return session.get("counter", COUNTERS[0])


def serving_at(counter):
    """The ticket currently called at this counter (counters live in the session,
    because the tickets table has no counter column)."""
    ticket_id = session.get("serving", {}).get(str(counter))
    t = db.session.get(Ticket, ticket_id) if ticket_id else None
    return t if t is not None and t.status == "called" else None


def get_clerk():
    """The clerk user who verifies tickets; created the first time it is needed."""
    clerk = db.session.scalar(db.select(User).where(User.role == "clerk").limit(1))
    if clerk is None:
        clerk = User(role="clerk")
        db.session.add(clerk)
        db.session.flush()
    return clerk


def back_to_dashboard():

    return redirect(url_for("staff_dashboard",
                            service_id=request.form.get("service_id", type=int)))


def call_ticket(t, counter):

    busy = serving_at(counter)
    if busy is not None and busy.id != t.id:
        flash(f"Counter {counter} is still serving {ticket_label(busy)}. "
              "Complete or skip it first.", "warning")
        return
    t.status = "called"
    t.called_at = func.now()  # the database fills in the time
    db.session.commit()
    session["serving"] = {**session.get("serving", {}), str(counter): t.id}
    flash(f"Calling {ticket_label(t)} to Counter {counter}.", "info")


@app.get("/staff")
def staff_dashboard():
    service_id = request.args.get("service_id", type=int)
    queue = waiting_list(service_id)  # one JOIN query for the whole queue

    services = all_services()
    counts = {s.id: 0 for s in services}
    waiting = {s.id: 0 for s in services}
    rows = db.session.execute(
        db.select(Ticket.service_id, Ticket.status, func.count())
        .where(Ticket.status.in_(["waiting", "called"]))
        .group_by(Ticket.service_id, Ticket.status)).all()
    for sid, status, n in rows:
        counts[sid] = counts.get(sid, 0) + n
        if status == "waiting":
            waiting[sid] = waiting.get(sid, 0) + n

    today = datetime.now(PH_TIME).replace(hour=0, minute=0, second=0, microsecond=0)
    served_count = db.session.scalar(
        db.select(func.count()).select_from(Ticket)
        .where(Ticket.status.in_(["served", "completed"]),
               Ticket.created_at >= today))
    avg_seconds = db.session.scalar(
        db.select(func.avg(func.extract("epoch", Ticket.called_at - Ticket.created_at)))
        .where(Ticket.called_at.is_not(None)))

    counter = current_counter()
    return render_template(
        "staff.html", queue=queue, services=services, selected=service_id,
        counts=counts, waiting=waiting, total=sum(counts.values()),
        now_serving=serving_at(counter), counter=counter, counters=COUNTERS,
        clerk=CLERK, served_count=served_count,
        avg_wait=round(avg_seconds / 60) if avg_seconds is not None else None)


@app.get("/staff/reports")
def staff_reports():
    return render_template("reports.html", days=daily_summary(),
                           services=services_today(), eod=end_of_day())


@app.post("/staff/counter")
def set_counter():
    counter = request.form.get("counter", type=int)
    if counter in COUNTERS:
        session["counter"] = counter
    return back_to_dashboard()


@app.post("/staff/call-next/<int:service_id>")
def call_next(service_id):
    service = db.get_or_404(Service, service_id)
    counter = current_counter()
    busy = serving_at(counter)
    if busy is not None:  # check the counter first, so we never lock a ticket we won't call
        flash(f"Counter {counter} is still serving {ticket_label(busy)}. "
              "Complete or skip it first.", "warning")
        return back_to_dashboard()

    t = call_next_ticket(service_id)  # one short transaction: lock, call, commit
    if t is None:
        flash(f"No one is waiting for {service.name}.", "warning")
    else:
        session["serving"] = {**session.get("serving", {}), str(counter): t.id}
        flash(f"Calling {ticket_label(t)} to Counter {counter}.", "info")
    return back_to_dashboard()


STAFF_ACTIONS = {"call": "called", "serve": "served", "skipped": "skipped"}


@app.post("/staff/tickets/<int:ticket_id>/<action>")
def staff_action(ticket_id, action):
    new_status = STAFF_ACTIONS.get(action)
    if new_status is None and action != "verify":
        abort(404)
    t = db.get_or_404(Ticket, ticket_id)

    if action == "verify":
        t.verified_by = get_clerk().id
        t.verified_at = func.now()
        db.session.commit()
        flash(f"{ticket_label(t)} verified.", "success")
    elif t.status not in ("waiting", "called"):
        flash(f"{ticket_label(t)} is already {t.status}.", "warning")
    elif new_status == "called":
        call_ticket(t, current_counter())  # sets status and called_at
    else:
        t.status = new_status
        db.session.commit()
        flash(f"Ticket #{ticket_id} marked {new_status}.", "info")
    return back_to_dashboard()


@app.post("/staff/tickets/<int:ticket_id>/delete")
def delete_ticket(ticket_id):
    t = db.get_or_404(Ticket, ticket_id)
    db.session.delete(t)  # hard delete: the row is gone for good
    db.session.commit()
    flash(f"Ticket #{ticket_id} was deleted.", "warning")
    return back_to_dashboard()

# priority level = 1 service lang
PRIORITY_SERVICE = {"regular": "Regular", "pwd": "Priority"}


def service_named(name):
    return db.session.scalar(db.select(Service).filter_by(name=name))


""" to change the priority level of a ticket """
@app.post("/staff/tickets/<int:ticket_id>/priority")
def set_priority(ticket_id):
    t = db.get_or_404(Ticket, ticket_id)
    priority_level = request.form.get("priority_level")
    if priority_level not in ("regular", "pwd"):
        flash("Choose regular or PWD.", "danger")
    elif t.status not in ("waiting", "called"):
        flash(f"{ticket_label(t)} is already {t.status}.", "warning")
    elif (service := service_named(PRIORITY_SERVICE[priority_level])) is None:
        flash(f"There is no “{PRIORITY_SERVICE[priority_level]}” service. Add it in Manage services.", "danger")
    else:
        t.service = service
        t.priority_level = priority_level
        t.verified_by = get_clerk().id  # the clerk who checked the ID
        t.verified_at = func.now()
        db.session.commit()
        flash(f"{ticket_label(t)} priority set to {priority_level.upper()} after ID check.", "success")
    return back_to_dashboard()


def metrics_filename():
    return f"performance_metrics_{datetime.now(PH_TIME):%Y-%m-%d}.csv"


@app.get("/staff/metrics.csv")
def metrics_csv():
    start = datetime.now(PH_TIME).replace(hour=0, minute=0, second=0, microsecond=0)
    joined_today = and_(Ticket.created_at >= start, Ticket.created_at < start + timedelta(days=1))
    served = Ticket.status.in_(["served", "completed"])
    wait = func.extract("epoch", Ticket.called_at - Ticket.created_at)  # seconds from joining to being called

    (total, n_served, n_skipped, n_left, n_waiting, n_called,
     n_pwd, n_regular, n_verified, avg_seconds) = db.session.execute(
        db.select(
            func.count(),
            func.count().filter(served),
            func.count().filter(Ticket.status == "skipped"),
            func.count().filter(Ticket.status == "left"),
            func.count().filter(Ticket.status == "waiting"),
            func.count().filter(Ticket.status == "called"),
            func.count().filter(Ticket.priority_level == "pwd"),
            func.count().filter(Ticket.priority_level == "regular"),
            func.count().filter(Ticket.verified_at.is_not(None)),
            func.avg(wait),
        ).where(joined_today)).one()

    by_service = db.session.execute(
        db.select(
            Service.name,
            func.count(Ticket.id),
            func.count(Ticket.id).filter(served),
            func.count(Ticket.id).filter(Ticket.status == "skipped"),
            func.count(Ticket.id).filter(Ticket.status == "left"),
            func.avg(wait),
        )
        .select_from(Service)
        .outerjoin(Ticket, and_(Ticket.service_id == Service.id, joined_today))
        .group_by(Service.id, Service.name)
        .order_by(Service.name)).all()

    def minutes(seconds):
        return f"{seconds / 60:.1f}" if seconds is not None else "N/A"

    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Metric", "Value"])
    w.writerow(["Report date", f"{start:%Y-%m-%d}"])
    w.writerow(["Generated at (Philippine time)", f"{datetime.now(PH_TIME):%Y-%m-%d %H:%M}"])
    w.writerow(["Total tickets joined", total])
    w.writerow(["Total served", n_served])
    w.writerow(["Total skipped", n_skipped])
    w.writerow(["Total left the queue", n_left])
    w.writerow(["Still waiting", n_waiting])
    w.writerow(["Still being served", n_called])
    w.writerow(["Average wait time (minutes)", minutes(avg_seconds)])
    w.writerow(["Priority (PWD) tickets", n_pwd])
    w.writerow(["Regular tickets", n_regular])
    w.writerow(["Priority ratio (% of tickets that are PWD)",
                f"{n_pwd / total * 100:.1f}" if total else "N/A"])
    w.writerow(["Tickets with ID verified", n_verified])
    w.writerow([])
    w.writerow(["By service"])
    w.writerow(["Service", "Tickets", "Served", "Skipped", "Left", "Average wait (minutes)"])
    for name, n, s, sk, lf, avg in by_service:
        w.writerow([name, n, s, sk, lf, minutes(avg)])

    # the BOM lets Excel read the file as UTF-8
    return Response("﻿" + out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{metrics_filename()}"'})


@app.get("/staff/services")
def services_list():
    return render_template("services.html", services=all_services())


@app.post("/staff/services")
def service_create():
    name = request.form.get("name", "").strip()
    minutes = request.form.get("avg_minutes", type=int)
    if not name or len(name) > 80 or not minutes or minutes <= 0:
        flash("Enter a name (up to 80 characters) and minutes greater than 0.", "danger")
        return redirect(url_for("services_list"))
    db.session.add(Service(name=name, avg_minutes=minutes))
    try:
        db.session.commit()
        flash(f"Service “{name}” added.", "success")
    except IntegrityError:
        db.session.rollback()
        flash(f"A service named “{name}” already exists.", "danger")
    return redirect(url_for("services_list"))


@app.post("/staff/services/<int:service_id>")
def service_edit(service_id):
    s = db.get_or_404(Service, service_id)
    name = request.form.get("name", "").strip()
    minutes = request.form.get("avg_minutes", type=int)
    if not name or len(name) > 80 or not minutes or minutes <= 0:
        flash("Enter a name (up to 80 characters) and minutes greater than 0.", "danger")
        return redirect(url_for("services_list"))
    s.name = name
    s.avg_minutes = minutes
    # an unticked checkbox is not sent at all
    s.active = request.form.get("active") == "on"
    try:
        db.session.commit()
        flash(f"Service “{name}” updated.", "success")
    except IntegrityError:
        db.session.rollback()
        flash(f"A service named “{name}” already exists.", "danger")
    return redirect(url_for("services_list"))


@app.post("/staff/services/<int:service_id>/delete")
def service_delete(service_id):
    s = db.get_or_404(Service, service_id)
    name = s.name
    if s.tickets:
        flash(f"“{name}” has tickets, so it cannot be deleted. Turn it off instead.", "danger")
        return redirect(url_for("services_list"))
    db.session.delete(s)
    db.session.commit()
    flash(f"Service “{name}” deleted.", "warning")
    return redirect(url_for("services_list"))


@app.route("/hello")
def hello():

    return "Hello, CCC181!"


if __name__ == "__main__":

    app.run(debug=True)