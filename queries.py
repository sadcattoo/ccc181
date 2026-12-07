"""SQL queries for the queue, written with text() and named parameters."""
from sqlalchemy import text

from models import Ticket, db

# Staff dashboard: every waiting or called ticket with its customer and service,
# in ONE query (three tables joined) instead of one query per row (N+1).
# Our users table has no name column (customers join anonymously), so the
# users join gives the customer id; the label (e.g. R-12) is built in SQL so the
# template does not need to load each ticket's service.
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
