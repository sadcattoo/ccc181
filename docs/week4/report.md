# Report

## 1. Title details

| | |
| --- | --- |
| **App name** | MerQueueRy |
| **Setting** | Pharmacy counter where customers buy medicine |
| **Full name** | Joshua Khent G. Kenezo |
| **Student ID** | 2023-2491 |
| **Section** | CS3B |
| **Date** | December 02, 2026 |
| **Pull request** | |

## 2. Requirements
- **Functional requirements:** 11 (MQ-01 to MQ-11)
- **Non-functional requirements:** 6 (NFR-01 to NFR-06)
- **MVP:** 
    1. Must Functional requirements: MQ-01, MQ-02, MQ-04, MQ-05, MQ-06, MQ-07, MQ-08, MQ-09
    2. Must non-functional requirements: NFR-01, NFR-02, NFR-03, NFR-04, NFR-05
- **Feedback from my setting:** I have reviewed the details of the queuing system and see a redundancy between MQ-09 and MQ-10. Since you have already starred them, I can easily select the top three requirements: MQ-01, MQ-05, and MQ-09.
- **Full requirements:** [requirements.md](../requirements.md)

## 3. ERD
![ERD](screenshots/erd.png)

One user has many tickets. One service has many tickets. One user (a clerk) verifies many tickets. Each ticket belongs to exactly one user and exactly one service, and is verified by at most one user.

- **Full schema design:** [docs/week4/schema.md](schema.md)

## 4. Schema
```
\dt users
 Column |         Type          | Collation | Nullable |              Default              
--------+-----------------------+-----------+----------+-----------------------------------
 id     | integer               |           | not null | nextval('users_id_seq'::regclass)
 role   | character varying(20) |           | not null | 
 Indexes:
    "users_pkey" PRIMARY KEY, btree (id)
Check constraints:
    "ck_users_role" CHECK (role::text = ANY (ARRAY['customer'::character varying, 'clerk'::character varying]::text[]))
Referenced by:
    TABLE "tickets" CONSTRAINT "tickets_user_id_fkey" FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT
    TABLE "tickets" CONSTRAINT "tickets_verified_by_fkey" FOREIGN KEY (verified_by) REFERENCES users(id) ON DELETE RESTRICT
```

```
\dt tickets
     Column     |           Type           | Collation | Nullable |               Default               
----------------+--------------------------+-----------+----------+-------------------------------------
 id             | integer                  |           | not null | nextval('tickets_id_seq'::regclass)
 user_id        | integer                  |           | not null | 
 service_id     | integer                  |           | not null | 
 status         | character varying(20)    |           | not null | 'waiting'::character varying
 priority_level | character varying(20)    |           | not null | 'regular'::character varying
 created_at     | timestamp with time zone |           | not null | now()
 called_at      | timestamp with time zone |           |          | 
 verified_by    | integer                  |           |          | 
 verified_at    | timestamp with time zone |           |          | 
Indexes:
    "tickets_pkey" PRIMARY KEY, btree (id)
Check constraints:
    "ck_tickets_called_at" CHECK (called_at IS NULL OR called_at >= created_at)
    "ck_tickets_priority_level" CHECK (priority_level::text = ANY (ARRAY['regular'::character varying, 'pwd'::character varying]::text[]))
    "ck_tickets_status" CHECK (status::text = ANY (ARRAY['waiting'::character varying, 'called'::character varying, 'served'::character varying, 'comple
ted'::character varying, 'skipped'::character varying, 'left'::character varying]::text[]))
Foreign-key constraints:
    "tickets_service_id_fkey" FOREIGN KEY (service_id) REFERENCES services(id) ON DELETE RESTRICT
    "tickets_user_id_fkey" FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT
    "tickets_verified_by_fkey" FOREIGN KEY (verified_by) REFERENCES users(id) ON DELETE RESTRICT
```

```
\dt services
   Column    |         Type          | Collation | Nullable |               Default                
-------------+-----------------------+-----------+----------+--------------------------------------
 id          | integer               |           | not null | nextval('services_id_seq'::regclass)
 name        | character varying(80) |           | not null | 
 avg_minutes | integer               |           | not null | 
 active      | boolean               |           | not null | true
 Indexes:
    "services_pkey" PRIMARY KEY, btree (id)
    "services_name_key" UNIQUE CONSTRAINT, btree (name)
Check constraints:
    "ck_services_avg_minutes" CHECK (avg_minutes > 0)
Referenced by:
    TABLE "tickets" CONSTRAINT "tickets_service_id_fkey" FOREIGN KEY (service_id) REFERENCES services(id) ON DELETE RESTRICT
```

## 5. Design decisions
1. I placed `priority_level` in `tickets` because priority can vary per transaction, not per user.
2. I added a `status` field to `tickets` to track each ticket's progress, such as waiting, called, served, or completed.
3. I added `verified_by` and `verified_at` to `tickets` to track which clerk verified each ticket and when.

## 6. Self-review
#### Main Problems Found and Changes Made

1. **Redundant Status:** Replaced `no_show` with `skipped` to avoid duplicate status terms.

2. **Unused Column:** Removed `avg_minutes` because no requirement needed estimated waiting time.

3. **Duplicate Tickets:** Added a partial unique index to prevent users from having multiple waiting tickets for the same service.

4. **Missing Call Time:** Added a CHECK constraint requiring `called_at` for tickets with `called`, `served`, `completed`, or `skipped` status.

5. **Incomplete Verification:** Added a CHECK constraint requiring `verified_by` and `verified_at` to always be set together.

## 7. Migrations
1. **b42741b56ba7_initial_tables.py** – Creates the initial users, services, and tickets tables with their columns, constraints, and relationships.

2. **8902dcc180fa_add_services_active.py** – Adds an active column to the services table, defaulting to true, to track service availability.

## 8. CRUD
### Create
![create](screenshots/create.png)
**Route** - `POST /tickets`
- MQ-02 and MQ-01

### Read
![read](screenshots/read.png)
**Route** - `GET /queue/<ticket_id>`
- MQ-04

### Update
![update](screenshots/update.png)
**Route** - `POST /staff/call-next/<service_id>`
- MQ-07

### Delete
#### Soft Delete
![soft delete](screenshots/softdelete.png)
**Route** - `POST /queue/<ticket_id>/leave`
- MQ-06

### Hard Delete
![hard delete](screenshots/harddelete.png)
**Route** - `POST /staff/services/<service_id>/delete`

## 9. Validation
Tests confirmed that Flask and PostgreSQL prevent invalid data, duplicate service names, and deletion of users or services with existing tickets.

**Most Useful PostgreSQL Error:**

```
ERROR: insert or update on table "tickets" violates foreign key constraint "tickets_service_id_fkey"
```

This confirmed that tickets cannot reference nonexistent services.

## 10. Persistence:
**Before restart:**
![Dashboard before restart](screenshots/11a.before.dashboard.png)
![Terminal before restart](screenshots/11a.before.terminal.png)

**After restart:**
![Dashboard after restart](screenshots/11a.after.dashboard.png)
![Terminal after restart](screenshots/11a.after.terminal.png)

Tickets are successfully preserved after restarting the application, ensuring no ticket data is lost.

## 11. Reflection
The hardest part this week was getting the database design to match the requirements, especially deciding what to store and what to compute, and keeping soft delete separate from hard delete. The requirement I found hardest to write in a testable way was MQ-01, because "served first" is vague. It needs a clear rule, like "a waiting pwd ticket is called before any waiting regular ticket for the same service." 

One report my staff persona would want is: "how many people left the queue before being called, per service, per day."

## 12. Declaration
I used Claude to help me finished this week's activity. I used it to correct my grammar, teach me how to solve errors, and show me what causes the bugs and errors.