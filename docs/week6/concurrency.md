# Concurrency

### 1. With `FOR UPDATE`

Both terminals ran:

```sql
BEGIN;
SELECT id FROM tickets WHERE service_id = 1 AND status = 'waiting'
ORDER BY created_at, id LIMIT 1 FOR UPDATE;
```

What happened: terminal 1 got ticket **9**. Terminal 2 ran the same `SELECT` and
**waited** with no result, because terminal 1's transaction had locked row 9. It
could only continue after terminal 1 ran `COMMIT;`.

![FOR UPDATE](screenshots/concurrency-for-update.png)

### 2. With `FOR UPDATE SKIP LOCKED`

Both terminals ran the same lines with `FOR UPDATE SKIP LOCKED` at the end.

What happened: terminal 1 got ticket **9** and kept it locked. Terminal 2 did **not**
wait: it skipped the locked row 9 and returned the next waiting ticket, **12**, right
away. Two clerks pressing Call next at the same moment get two different tickets.

![SKIP LOCKED](screenshots/concurrency-skip-locked.png)

## A race in our own setting

**Two clerks add the same service at the same time.** At MerQueueRy pharmacy, two staff
on the Manage services page both add a new lane such as "Senior" a moment apart.
Each request checks nothing and inserts, so without protection we would get two
"Senior" services, and customers would be split between two lines.

**What protects it:** a UNIQUE constraint. `services.name` is `unique=True` in
`models.py`, so the database rejects the second insert even if both requests run at
the same instant. `service_create` catches the `IntegrityError`, rolls back, and
shows "A service named ... already exists."

**Calling the same customer from two counters** is protected by a row lock
(`FOR UPDATE SKIP LOCKED`, above). A UNIQUE constraint cannot help there, because
nothing is inserted: two requests change the same existing row.
