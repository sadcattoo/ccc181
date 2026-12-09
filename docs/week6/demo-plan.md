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
We have users, services and tickets, and a ticket connects a user to a service. The
foreign keys are RESTRICT, so you can't delete a service that still has tickets, you
turn it off instead. When a customer leaves, the ticket just becomes `left`, so it
still counts in the reports.

**Queries: Walk me through this join. Where is your index used?**
The dashboard joins tickets with services and users in one query, so it doesn't run
one query per ticket. My index `ix_tickets_waiting` only holds waiting tickets, and
it's used for the waiting line of a service. With it the query went from 36 ms to 18 ms.

**Concurrency: What if two users do this at the same moment?**
If two clerks press Call next together, `SKIP LOCKED` gives them different tickets, I
tested it in two terminals. If two staff add the same service, the UNIQUE name stops
the second one.

**API design: Why this status code? Why PATCH and not PUT?**
422 means a field is wrong, and 409 means the request is fine but the ticket can't go
there from its current status, like waiting to served. I use PATCH because I only
change one field, PUT would mean sending the whole ticket.

**Validation: What stops bad data if someone skips your form?**
The API checks every field on the server and returns 422 with the field that is wrong.
And if something still gets through, the database has CHECK constraints on status and
priority level.

**Process: Show the issue, branch and pull request for this feature.**
Issue #6, branch `feature/week6-api`, my commits end in `(#6)`, and PR #7 closes the
issue.
