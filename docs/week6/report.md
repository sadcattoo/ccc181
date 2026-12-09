# Week 6 Report: queries, reports and REST API

## 1. Title details

| | |
| --- | --- |
| **App name** | MerQueueRy |
| **Setting** | Pharmacy counter where customers buy medicine |
| **Full name** | Joshua Khent G. Kenezo |
| **Student ID** | 2023-2491 |
| **Section** | CS3B |
| **Date** | December 09, 2026 |
| **Pull request** | TODO: paste the PR link here after opening it |

## 2. Plan

This week MerQueueRy moved from ORM lookups to real SQL: one join for the staff
dashboard, a window function for the customer's place in line, reports with
aggregates, a CTE, a LEFT JOIN and a subquery, a safe Call next with
`FOR UPDATE SKIP LOCKED`, indexes measured with `EXPLAIN ANALYZE`, and a JSON REST API
under `/api/v1` with its own resource, the **priority lane**. The plan lists the
questions the app asks (who asks, which requirement, which kind of query) and the API
endpoints.

- **Full plan:** [plan.md](plan.md)
- **API documentation:** [docs/api.md](../api.md)
- **Requirements built this week:** MQ-01, MQ-02, MQ-04, MQ-06, MQ-07, MQ-08, MQ-09,
  MQ-10, MQ-11 ([requirements.md](../requirements.md))

## 3. Queries

All queries are in `queries.py`, written with `text()` and named parameters (no
f-strings). More detail and the N+1 count are in [queries.md](queries.md).

### Join: the staff dashboard in one query (MQ-07, MQ-01)

```sql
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
```

One query returns every row the dashboard needs, with the label (for example `P-12`)
built in SQL. `id` is the tiebreaker so the order never changes between page loads.

![Staff dashboard](screenshots/dashboard.png)

### Window function: position in line (MQ-04, MQ-01)

```sql
WITH line AS (
    SELECT id,
           ROW_NUMBER() OVER (PARTITION BY service_id
                              ORDER BY (priority_level = 'pwd') DESC, created_at, id) AS position,
           COUNT(*)     OVER (PARTITION BY service_id)                                   AS in_line
    FROM tickets
    WHERE status = 'waiting'
)
SELECT position, in_line FROM line WHERE id = :ticket_id
```

Each service has its own line (`PARTITION BY service_id`); PWD tickets come first,
then the oldest, then `id`. My place shows "You are number N of M", and its status
badge turns red (**Waiting long**) when the subquery below says so.

![My place](screenshots/my-place.png)

### Report 1: daily summary, GROUP BY, FILTER and a CTE (MQ-11)

```sql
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
```

`100.0 *` avoids integer division. Dates are in Philippine time.

![Daily summary on the Reports page](screenshots/reports-daily.png)

### Report 2: today by service, LEFT JOIN (MQ-11)

```sql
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
```

The date condition is in `ON`, not `WHERE`, so a service with no tickets today still
shows with 0.

![Today by service on the Reports page](screenshots/reports-by-service.png)

### Subquery: waiting longer than average (MQ-07, MQ-11)

The `waiting_long` column in the dashboard join above uses a scalar subquery: a ticket
is "waiting long" when it has waited longer than the average wait. The dashboard shows
it as a red **Waiting long** badge in the Status column (see the dashboard screenshot).
The customer's My place page uses the same rule (`is_waiting_long()` in `queries.py`), so
a customer who has waited longer than average sees the same red badge instead of
"Waiting".

![Waiting long on the dashboard](screenshots/dashboard.png)

### Our staff persona's report: end-of-day metrics (MQ-11)

DocG, the clerk, exports these at closing time (also as CSV from the Reports page).

```sql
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
```

![End-of-day metrics on the Reports page](screenshots/reports-end-of-day.png)

## 4. Correctness

Test data (Dec 08, 2026): 6 tickets joined today, 3 for Priority (PWD) and 3 for
Regular. 3 were served (1 Priority, 2 Regular), 1 left the queue, none skipped.

| Query | Expected (by hand) | Actual | Match? |
| --- | --- | --- | --- |
| Daily summary, today | joined 6, served 3, skipped 0, left 1, 3/6 = 50.0% | joined 6, served 3, skipped 0, left 1, 50.0% | Yes |
| Today by service | Priority 3, Regular 3 (3 + 3 = 6 joined) | Priority 3, Regular 3 | Yes |
| End of day, today | served 3 of 6, PWD 3/6 = 50.0%, skipped 0 | served 3 of 6, PWD 50.0%, skipped 0 | Yes |
| Average wait, today | (1 x 0 min + 2 x 259 min) / 3 = 172.7, about 173 min | 173 min | Yes |

## 5. Concurrency

Two psql terminals ran the "next waiting ticket" `SELECT` at the same time
([concurrency.md](concurrency.md)).

- **With `FOR UPDATE`:** terminal 1 got ticket 9; terminal 2 **waited** until terminal 1
  committed.
- **With `FOR UPDATE SKIP LOCKED`:** terminal 1 got ticket 9; terminal 2 skipped the
  locked row and got ticket **12** right away. Two clerks pressing Call next at the same
  moment get two different customers.

![FOR UPDATE](screenshots/concurrency-for-update.png)

![SKIP LOCKED](screenshots/concurrency-skip-locked.png)

The app's `call_next()` in `queries.py` uses `.with_for_update(skip_locked=True)`, PWD
first, then the oldest, then `id`.

**The race in our own setting:** two staff add the same service (for example "Senior")
at the same moment. `services.name` is UNIQUE, so the database rejects the second
insert; the app catches the `IntegrityError` and shows "A service named ... already
exists."

## 6. Performance

Measured on 200,000 test tickets ([performance.md](performance.md)):

```sql
EXPLAIN ANALYZE
SELECT id FROM tickets
WHERE service_id = 2 AND status = 'waiting'
ORDER BY created_at, id;
```

| | Before | After |
| --- | --- | --- |
| How rows were found | Seq Scan on tickets | Bitmap Index Scan on `ix_tickets_waiting` |
| Rows read and thrown away | 189,871 | 0 |
| Time to find the rows | 22.3 ms | 6.7 ms |
| Execution Time | 36.3 ms | 17.6 ms (about 2x faster) |

**What changed:** the migration `bb8fcedd6165_add_ticket_indexes.py` added a partial
index `ix_tickets_waiting (service_id, created_at) WHERE status = 'waiting'` and an
index on `created_at` for the reports. Before, PostgreSQL read every ticket and threw
away almost all of them; after, it went straight to the waiting tickets of service 2
through the index. The full plans are in [performance.md](performance.md).

## 7. API

Blueprint in `api.py`, every path under `/api/v1`, one JSON error shape
`{"title", "status", "errors"?}` for 400, 404, 405, 409, 422 and 500.

| Method and path | Purpose | Success | Errors | Requirement |
| --- | --- | --- | --- | --- |
| `GET /api/v1/services` | List active services | 200 | 405 | MQ-02 |
| `GET /api/v1/tickets?status=waiting&service_id=1&limit=20&offset=0` | List tickets, filtered and paged | 200 | 400 | MQ-07, MQ-09 |
| `GET /api/v1/tickets/{id}` | One ticket with its position in line | 200 | 404 | MQ-04 |
| `POST /api/v1/tickets` | Join the queue for a service | 201 | 400, 422 | MQ-02, MQ-01 |
| `PATCH /api/v1/tickets/{id}` | Change status (call, serve, complete, skip, leave, put back) | 200 | 404, 409, 422 | MQ-06, MQ-08 |
| `GET /api/v1/priority-lane?service_id=2` | **Our own resource:** waiting PWD tickets in serving order | 200 | 400, 404 | MQ-01 |
| `PATCH /api/v1/tickets/{id}/priority` | Clerk verifies the ID and sets `regular` or `pwd` | 200 | 404, 409, 422 | MQ-09, MQ-10 |
| `DELETE /api/v1/tickets/{id}` | Remove a mistaken ticket | 204 | 404 | MQ-06 |
| `POST /api/v1/services/{id}/call-next` | Call the next waiting ticket, priority lane first | 200 | 404, 409 | MQ-01, MQ-07 |

**Success:** `POST /api/v1/tickets` returns **201 Created** with a `Location` header.

![API success](screenshots/api-success.png)

**Error:** `PATCH /api/v1/tickets/{id}` with `{"status": "served"}` on a waiting ticket
returns **409** "Cannot go from waiting to served."

![API error](screenshots/api-error.png)

## 8. Tests

The exported collection [merqueuery.postman_collection.json](merqueuery.postman_collection.json)
has 23 requests, a success and a failure request for every endpoint. Every request
checks the status code and the response body (50 tests). All pass in the Collection
Runner.

![Postman Collection Runner](screenshots/postman-runner.png)

## 9. Reflection

- **What was hardest:** Postman as a story. Requests depend on each other through variables (regular_id, ticket_id). Reordering them broke the run, and the export left base_url empty because only the Current value was set.
- **One thing I would change in the API before the Flutter app uses it:** Protect staff actions. Anyone who knows the URL can call PATCH status, DELETE or call-next. Before a phone app is out there, these need staff login.

## 10. Declaration

I used Claude to help me finished this week's activity. I used it to correct my grammar, teach me how to solve errors, and show me what causes the bugs and errors.

