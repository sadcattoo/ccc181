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

Result: 3. Rows on the dashboard: TODO. They match: TODO (yes/no).
