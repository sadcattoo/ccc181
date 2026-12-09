# Week 6 Plan: MerQueueRy queries and API

## 1a. The questions our app asks

| Question | Who asks | Requirement | Kind of query |
| --- | --- | --- | --- |
| Which services can I join? | Customer | MQ-02 | Simple SELECT with `WHERE active` |
| What is my ticket number, status, and how many people are ahead of me? | Customer | MQ-04 | Window function (`ROW_NUMBER` over waiting tickets, priority first, then `created_at`, then `id`) |
| Who is waiting, with their ticket number, service and priority level? | Clerk | MQ-07, MQ-01 | JOIN of three tables (tickets, users, services) |
| Who is next for this service (priority lane first)? | Clerk | MQ-01, MQ-07 | `ORDER BY (priority_level = 'pwd') DESC, created_at, id` with `LIMIT 1 FOR UPDATE SKIP LOCKED` |
| Which called tickets are still waiting for a result (served, completed or skipped)? | Clerk | MQ-08 | Filtered SELECT on `status = 'called'` |
| Which priority tickets are not yet verified, and who verified the rest? | Clerk | MQ-09 | LEFT JOIN tickets to users (`verified_by`), condition for the clerk in `ON` |
| How many joined, were served, were skipped or left today, per service, including services with no tickets? | Clerk | MQ-11 | LEFT JOIN with GROUP BY and `FILTER`, in a CTE (today's filter in `ON`) |
| **Report:** end-of-day metrics: average wait time, total served, priority ratio, total skipped | Clerk (staff persona, exporting to CSV) | MQ-11 | CTE with aggregates and `FILTER`; wait time is `called_at - created_at`; ratio uses `100.0 *` to avoid integer division |
| Who has waited longer than the average wait today? | Clerk | MQ-07, MQ-11 | Scalar subquery |

## 1b. Our API endpoints

| Method and path | Purpose | Success | Errors | Requirement |
| --- | --- | --- | --- | --- |
| `GET /api/v1/services` | List active services | 200 | | MQ-02 |
| `POST /api/v1/tickets` | Join the queue for a service (body: `service_id`, optional `priority_level`) | 201 | 400, 404, 422 | MQ-02, MQ-01 |
| `GET /api/v1/tickets?status=waiting&service_id=1&page=1` | List tickets, filtered and paged (staff view, with service and priority) | 200 | 400 | MQ-07, MQ-09 |
| `GET /api/v1/tickets/{id}` | One ticket with status and people ahead | 200 | 404 | MQ-04 |
| `PATCH /api/v1/tickets/{id}` | Change status: serve, complete, skip, leave | 200 | 404, 409, 422 | MQ-06, MQ-08 |
| `POST /api/v1/services/{id}/call-next` | Call the next waiting ticket, priority lane first | 200 | 404, 409 | MQ-01, MQ-07 |
| `GET /api/v1/priority-lane?service_id=1` | **Our own resource:** the priority lane, waiting `pwd` tickets in serving order | 200 | 400, 404 | MQ-01 |
| `PATCH /api/v1/tickets/{id}/priority` | Clerk verifies the ID at the counter and sets `regular` or `pwd` (records `verified_by`, `verified_at`) | 200 | 404, 409, 422 | MQ-09, MQ-10 |
| `GET /api/v1/reports/daily-metrics?date=2026-12-02` | End-of-day metrics as JSON | 200 | 400 | MQ-11 |
| `GET /api/v1/reports/daily-metrics?date=2026-12-02&format=csv` | Same metrics as `performance_metrics_<date>.csv` download | 200 | 400 | MQ-11 |


## Requirements marked *This week*

MQ-01, MQ-02, MQ-04, MQ-06, MQ-07, MQ-08, MQ-09, MQ-10, MQ-11
(MQ-05 *Dropped*.)