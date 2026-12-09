# Week 6 Demo plan: MerQueueRy (7 minutes)

Initial presentation: web app and API. For the final demonstration on December 16,
add 2 to 3 minutes for the Flutter app and any fixes from the December 2 feedback.

| Time | Part | What I will show |
| --- | --- | --- |
| 1 min | **Problem** | MerQueueRy is a pharmacy queue. **Pet**, a PWD customer, gets backache from standing in a long line with a paper ticket. **DocG**, the clerk, has to tell priority and regular customers apart by hand and makes mistakes when it is busy. MVP: join a Regular or Priority lane from a phone, see My place, and the clerk calls the priority lane first (MQ-01, MQ-02, MQ-04, MQ-07). |
| 2 min | **User flow** | Phone-width browser (DevTools, 375 px): **Join** → pick **Priority** → **My place** shows ticket P-n, status and people ahead (a ticket that has waited longer than average shows a red **Waiting long** badge). Second tab as DocG: **Staff dashboard** → set counter → **Call next** on Priority → ticket shows *called* on the phone tab → **Completed**. Call a Regular ticket and, under *After checking ID, set priority*, pick **PWD** → **Confirm** to move it to the Priority lane (MQ-10). |
| 1 min | **Data** | ERD (`docs/week4/screenshots/erd.png`): users, services, tickets with two foreign keys to users (`user_id`, `verified_by`). In psql: `SELECT * FROM tickets ORDER BY id DESC LIMIT 1;` to show the ticket I just served. Then the **Reports** page: daily summary, today by service, end-of-day metrics, and the CSV download (MQ-11). |
| 2 min | **API** | Postman: **Run collection** on *MerQueueRy API*: 23 requests, 50 tests, all green. Then send one request that must fail: `PATCH /api/v1/tickets/{id}` with `{"status": "served"}` on a waiting ticket → **409** "Cannot go from waiting to served.", and `POST /api/v1/tickets` with `{"service_id": 999}` → **422** with `errors.service_id`. |
| 1 min | **Code** | `call_next` in `queries.py`: picks the oldest waiting ticket for the service, PWD first, with `FOR UPDATE SKIP LOCKED`, so two clerks pressing Call next at once never get the same person. |

## Failure plan

- **Before my turn:** start Docker Desktop, run `docker compose up -d`, then
  `flask --app app db upgrade` and `flask --app app seed`, then `flask --app app run`.
  Open the Join page, the Staff dashboard, the Reports page, Postman and a psql window
  (`docker compose exec db psql -U merqueuery`) in advance.
- **Have tickets ready:** join 4 or 5 tickets (a mix of Regular and Priority) before my
  turn, so the dashboard, reports and Postman have data.
- **If something fails live:** show the screenshots in `docs/week6/screenshots/`
  (Postman runner, concurrency test) and `docs/week4/screenshots/` (ERD, CRUD), and the
  real examples in `docs/api.md`.
- **If Postman's runner fails** because the data changed: re-run **List services**
  first (it sets `regular_id` and `priority_id`), then run the collection again.

## Answers to likely questions

**Data: Why these tables and keys? What happens on delete?**
Three tables: `users` (customer or clerk), `services` (the lanes, Regular and Priority)
and `tickets`, which links a user to a service. A ticket has two foreign keys to
`users`: `user_id` for the customer and `verified_by` for the clerk who checked the ID.
All foreign keys use `ON DELETE RESTRICT`, so you cannot delete a service or a user that
still has tickets; the app tells you to turn the service off (`active = false`) instead.
When a customer leaves, the ticket is a soft delete (`status = 'left'`) so it still
counts in reports. Only the clerk's Delete, and `DELETE /api/v1/tickets/{id}`, remove
the row for good.

**Queries: Walk me through this join. Where is your index used?**
The dashboard query joins `tickets` to `services` (for the service name and the label
like P-12) and to `users`, keeps the waiting and called tickets, and orders by `created_at`
then `id` as a tiebreaker (position in line puts PWD first with `ROW_NUMBER`). One query replaces one query per row (N+1).
The partial index `ix_tickets_waiting (service_id, created_at) WHERE status = 'waiting'`
is used for the waiting line of one service: Call next, position in line and the
dashboard. `EXPLAIN ANALYZE` changed from a Seq Scan (36.3 ms) to a Bitmap Index Scan
on `ix_tickets_waiting` (17.6 ms).

**Concurrency: What if two users do this at the same moment?**
Two clerks pressing Call next: `FOR UPDATE SKIP LOCKED` locks the first ticket for one
clerk and the other clerk skips it and gets the next one (shown in `concurrency.md`).
Two staff adding the same service: `services.name` is UNIQUE, so the second insert
fails and the app shows "already exists". Two customers joining at once each get their
own `id` from the database, so numbers never repeat.

**API design: Why this status code? Why PATCH and not PUT?**
201 + `Location` when a ticket is created, 204 with no body on delete, 400 when the body
is not JSON or a query parameter is wrong, 422 when the JSON is fine but a field is not
(with `errors` per field), 409 when the change is valid but not allowed from the
ticket's current status (for example waiting → served), and 404 for a missing ticket or
service. PATCH because we change only one field (`status` or `priority_level`); PUT
would mean sending the whole ticket.

**Validation: What stops bad data if someone skips your form?**
The API checks everything on the server: `service_id` must be an integer of an active
service, `status` must be one of the six statuses and an allowed next step (`NEXT`),
and `priority_level` must be `regular` or `pwd`. Behind that, the database has CHECK
constraints on `status`, `priority_level`, `role`, `avg_minutes > 0` and
`called_at >= created_at`, plus the foreign keys and the UNIQUE service name.

**Process: Show the issue, branch and pull request for this feature.**
Issue #6 on GitHub, branch `feature/week6-api`, one commit per part ending in `(#6)`,
and the pull request "Week 6: queries, reports and REST API for MerQueueRy" with
`Closes #6`, merged into `main` and tagged `week6`.
