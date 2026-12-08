"""SQL queries for the queue, written with text() and named parameters."""
from sqlalchemy import text

from models import Service, Ticket, User, db


WAITING_LIST = text("""
    SELECT t.id,
           u.id    AS customer_id,
           s.name  AS service,
           UPPER(LEFT(s.name, 1)) || '-' || t.id AS label,
           t.priority_level,
           t.status,
           t.created_at,
           t.created_at < now() - (
               SELECT AVG(called_at - created_at)
               FROM tickets
               WHERE called_at IS NOT NULL
           ) AS waiting_long
    FROM tickets t
    JOIN users u    ON u.id = t.user_id
    JOIN services s ON s.id = t.service_id
    WHERE t.status IN ('waiting', 'called')
      AND (CAST(:service_id AS integer) IS NULL OR t.service_id = :service_id)
    ORDER BY t.created_at, t.id
""")


def waiting_list(service_id=None):
    """Rows you can read like dicts: row.label, row.service, row.status ..."""
    return db.session.execute(WAITING_LIST, {"service_id": service_id}).mappings().all()


POSITION = text("""
    WITH line AS (
        SELECT id,
               ROW_NUMBER() OVER (PARTITION BY service_id
                                  ORDER BY (priority_level = 'pwd') DESC, created_at, id) AS position,
               COUNT(*)     OVER (PARTITION BY service_id)                                   AS in_line
        FROM tickets
        WHERE status = 'waiting'
    )
    SELECT position, in_line FROM line WHERE id = :ticket_id
""")


WAITING_LONG = text("""
    SELECT t.status = 'waiting'
           AND t.created_at < now() - (
               SELECT AVG(called_at - created_at)
               FROM tickets
               WHERE called_at IS NOT NULL
           )
    FROM tickets t
    WHERE t.id = :ticket_id
""")


def is_waiting_long(ticket_id):
    """Same rule as waiting_long on the dashboard: waiting longer than the average wait."""
    return bool(db.session.execute(WAITING_LONG, {"ticket_id": ticket_id}).scalar())


def queue_position(ticket_id):
    """Return (position, in_line) for a waiting ticket, or (None, None) if it is not waiting."""
    row = db.session.execute(POSITION, {"ticket_id": ticket_id}).first()
    return (row.position, row.in_line) if row else (None, None)


DAILY_SUMMARY = text("""
    WITH daily AS (
        SELECT (created_at AT TIME ZONE 'Asia/Manila')::date              AS day,
               COUNT(*)                                                   AS joined,
               COUNT(*) FILTER (WHERE status IN ('served', 'completed'))  AS served,
               COUNT(*) FILTER (WHERE status = 'skipped')                 AS skipped,
               COUNT(*) FILTER (WHERE status = 'left')                    AS left_queue
        FROM tickets
        GROUP BY 1
    )
    SELECT day, joined, served, skipped, left_queue,
           ROUND(100.0 * served / joined, 1) AS served_pct
    FROM daily
    ORDER BY day DESC
    LIMIT 7
""")


def daily_summary():
    return db.session.execute(DAILY_SUMMARY).mappings().all()


# Every service, even one with no tickets today: the date test is in ON, not
# WHERE, or the LEFT JOIN would turn back into an inner join.
SERVICES_TODAY = text("""
    SELECT s.name,
           COUNT(t.id) AS tickets,
           AVG(t.called_at - t.created_at) AS avg_wait
    FROM services s
    LEFT JOIN tickets t
           ON t.service_id = s.id
          AND (t.created_at AT TIME ZONE 'Asia/Manila')::date
              = (now() AT TIME ZONE 'Asia/Manila')::date
    GROUP BY s.name
    ORDER BY tickets DESC, s.name
""")


def services_today():
    return db.session.execute(SERVICES_TODAY).mappings().all()


END_OF_DAY = text("""
    WITH today AS (
        SELECT status,
               priority_level,
               called_at - created_at AS wait
        FROM tickets
        WHERE (created_at AT TIME ZONE 'Asia/Manila')::date
              = (now() AT TIME ZONE 'Asia/Manila')::date
    )
    SELECT COUNT(*)                                                  AS joined,
           COUNT(*) FILTER (WHERE status IN ('served', 'completed')) AS served,
           COUNT(*) FILTER (WHERE status = 'skipped')                AS skipped,
           AVG(wait)                                                 AS avg_wait,
           ROUND(100.0 * COUNT(*) FILTER (WHERE priority_level = 'pwd')
                 / NULLIF(COUNT(*), 0), 1)                           AS pwd_pct
    FROM today
""")


def end_of_day():
    return db.session.execute(END_OF_DAY).mappings().one()


# Call next (Part 5). FOR UPDATE SKIP LOCKED: the row we pick is locked until
# commit(), and a second clerk pressing Call next at the same moment skips that
# locked row and gets the next ticket, so two clerks never call the same person.
# Order matches POSITION: PWD priority lane first, then first come, then id.
def call_next(service_id):
    """Call the next waiting ticket for a service. Two staff can never get the same one."""
    stmt = (db.select(Ticket)
            .filter_by(service_id=service_id, status="waiting")
            .order_by((Ticket.priority_level == "pwd").desc(),
                      Ticket.created_at, Ticket.id)
            .limit(1)
            .with_for_update(skip_locked=True))
    t = db.session.scalars(stmt).first()
    if t is None:
        return None
    t.status = "called"
    t.called_at = db.func.now()
    db.session.commit()  # saves the change and releases the lock
    return t


PRIORITY_SERVICE = {"regular": "Regular", "pwd": "Priority"}


def service_named(name):
    return db.session.scalar(db.select(Service).filter_by(name=name))


def get_clerk():
    """The clerk user who verifies tickets; created the first time it is needed."""
    clerk = db.session.scalar(db.select(User).where(User.role == "clerk").limit(1))
    if clerk is None:
        clerk = User(role="clerk")
        db.session.add(clerk)
        db.session.flush()
    return clerk
