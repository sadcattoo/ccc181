# Week 6 Queries

## Part 2: The staff dashboard in one query (MQ-07, MQ-01)

**Problem (N+1):** the Week 4 dashboard loaded the tickets with one query and then
looked up related rows ticket by ticket while rendering, so the number of queries
grew with the queue.

**Fix:** `WAITING_LIST` in `queries.py` joins `tickets`, `users` and `services` and
returns every row the dashboard needs in one round trip. Our `users` table has no
`name` column (customers join without giving a name), so the query returns the
customer id and builds the ticket label (for example `R-12`) in SQL.

### SELECT count for one load of `/staff`

| | Tickets waiting or called | `SELECT` statements |
| --- | --- | --- |
| Before (Week 4 code) | 3 | 6 |
| After (one JOIN query) | 3 | 6 |

Counted from the `SQLALCHEMY_ECHO` log for one load of `/staff`. The lowercase
`select pg_catalog.version()` and `select current_schema()` lines are not counted:
they run only once, when Flask first connects.

The six queries are: the queue, the services, the counts per service, today's served
count, the average wait, and the ticket now being served. Only the first one changed:
the Week 4 `SELECT ... FROM tickets` became the `WAITING_LIST` join.

**Why the total did not drop:** in our app the N+1 was hidden. The services are
loaded in query 2, so when the template read `t.service.name` for each ticket,
SQLAlchemy found the service already in memory (its identity map) and sent no extra
`SELECT`, and the dashboard never reads the ticket's user. The old code still depended
on that luck: with the service list loaded later, or a page that shows the user, every
row would cost another query. The join makes the queue one query no matter how many
people are waiting, and the template no longer touches the ORM per row.

### Row-count check

```sql
SELECT count(*) FROM tickets WHERE status IN ('waiting', 'called');
```

Result: 3. Rows on the dashboard: 3. They match: yes.


## Part 4: Reports (MQ-11)

All report dates use Philippine time (`AT TIME ZONE 'Asia/Manila'`). "Served" means
status `served` or `completed`. We have no no-show status, so we count `skipped`.

### Daily summary: GROUP BY, FILTER and a CTE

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

### Today by service: LEFT JOIN, date condition in ON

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

### Our staff persona's report: end-of-day metrics (CTE + FILTER)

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

### Subquery: waiting longer than average (column added to `WAITING_LIST`)

```sql
t.created_at < now() - (
    SELECT AVG(called_at - created_at)
    FROM tickets
    WHERE called_at IS NOT NULL
) AS waiting_long
```

### Check the numbers by hand

Test data (Dec 08, 2026): 6 tickets joined today, 3 for Priority
(PWD) and 3 for Regular. 3 were served (1 Priority, 2 Regular), 1 left the queue,
none skipped.

| Query | Expected (by hand) | Actual | Match? |
| --- | --- | --- | --- |
| Daily summary, today | joined 6, served 3, skipped 0, left 1, 3/6 = 50.0% | joined 6, served 3, skipped 0, left 1, 50.0% | Yes |
| Today by service | Priority 3, Regular 3 (3 + 3 = 6 joined) | Priority 3, Regular 3 | Yes |
| End of day, today | served 3 of 6, PWD 3/6 = 50.0%, skipped 0 | served 3 of 6, PWD 50.0%, skipped 0 | Yes |
| Average wait, today | (1 x 0 min + 2 x 259 min) / 3 = 172.7, about 173 min | 173 min | Yes |

The overall average wait agrees with the per-service averages: the one Priority
ticket was called at once (0 min) and the two Regular tickets averaged 259 min.
