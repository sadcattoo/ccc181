"""SQL queries for the queue, written with text() and named parameters."""
from sqlalchemy import text

from models import Ticket, db


WAITING_LIST = text("""
    SELECT t.id,
           u.id    AS customer_id,
           s.name  AS service,
           UPPER(LEFT(s.name, 1)) || '-' || t.id AS label,
           t.priority_level,
           t.status,
           t.created_at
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


def queue_position(ticket_id):
    """Return (position, in_line) for a waiting ticket, or (None, None) if it is not waiting."""
    row = db.session.execute(POSITION, {"ticket_id": ticket_id}).first()
    return (row.position, row.in_line) if row else (None, None)
