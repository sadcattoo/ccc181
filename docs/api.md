# MerQueueRy API

Version 1. Every path starts with `/api/v1`. Requests and responses are JSON
(`Content-Type: application/json`). Run the app with `flask --app app run --debug`;
the base URL is `http://127.0.0.1:5000`.

## Endpoints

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

## Conventions

- **Errors** always have the same shape: `{"title": ..., "status": ...}`, plus
  `"errors": {field: message}` when specific fields are wrong. A wrong URL or method
  under `/api/v1` also answers in this shape (404, 405).
- **400** means the request could not be read (for example the body is not JSON or a
  query value is not a number). **422** means it was read but a value is wrong.
  **409** means the request is valid but conflicts with the ticket's current state.
- **Dates** are ISO 8601 strings in UTC, for example `2026-12-08T15:13:20+00:00`.
- **Keys** are snake_case.
- **Priority follows the service:** a ticket in the `Priority` service has
  `priority_level` `pwd`; in `Regular` it is `regular`.

### The ticket object

| Field | Meaning |
| --- | --- |
| `id` | Ticket number |
| `label` | Number shown to people: first letter of the service + id, e.g. `P-12` |
| `status` | `waiting`, `called`, `served`, `completed`, `skipped` or `left` |
| `priority_level` | `regular` or `pwd` |
| `service_id`, `service` | The service the ticket is for |
| `position`, `in_line` | "You are number `position` of `in_line`" (null when not waiting) |
| `created_at` | When the ticket joined |
| `called_at` | When it was called, or null |

### Allowed status changes

| From | To |
| --- | --- |
| `waiting` | `called`, `skipped`, `left` |
| `called` | `served`, `completed`, `skipped`, `waiting` (put back in line) |
| `served`, `completed`, `skipped`, `left` | nothing: the ticket is finished |

Any other change returns **409 Conflict**.

## About the examples

Every example below is a real response from the app. They run **from top to bottom**
on a database with the services `Regular` (id 1) and `Priority` (id 2) and five
waiting tickets: R-1, P-2, R-3, P-4 and R-5. Each request changes the data for the
ones after it: POST adds P-6, PATCH calls R-1, R-3 is moved to the priority lane,
P-6 is deleted, and Call next calls P-2. Ids, times and positions will differ if
your data is different.

---
### GET /api/v1/services

List the services customers can join (active only), sorted by name.

Example: `GET /api/v1/services`

**200 OK**

```json
[
  {
    "avg_minutes": 10,
    "id": 2,
    "name": "Priority"
  },
  {
    "avg_minutes": 10,
    "id": 1,
    "name": "Regular"
  }
]
```

Example: `DELETE /api/v1/services` (a method this path does not allow)

**405 Method Not Allowed**

```json
{
  "status": 405,
  "title": "Method Not Allowed"
}
```


---

### GET /api/v1/tickets

List tickets, oldest first (`created_at`, then `id`), one page at a time.

**Query parameters**

| Name | Default | Meaning |
| --- | --- | --- |
| `status` | `waiting` | One of the six statuses |
| `service_id` | all | Only tickets for this service |
| `limit` | 20 | Tickets per page, 1 to 100 |
| `offset` | 0 | How many tickets to skip |

Example: `GET /api/v1/tickets?service_id=2&limit=1&offset=0`

**200 OK**

```json
{
  "items": [
    {
      "called_at": null,
      "created_at": "2026-12-08T15:36:00.567781+00:00",
      "id": 2,
      "in_line": 2,
      "label": "P-2",
      "position": 1,
      "priority_level": "pwd",
      "service": "Priority",
      "service_id": 2,
      "status": "waiting"
    }
  ],
  "limit": 1,
  "offset": 0,
  "total": 2
}
```

Example: `GET /api/v1/tickets?status=nope`

**400 Bad Request**

```json
{
  "status": 400,
  "title": "Unknown status 'nope'."
}
```

---

### GET /api/v1/tickets/{id}

One ticket, with its position in its service's line.

Example: `GET /api/v1/tickets/2`

**200 OK**

```json
{
  "called_at": null,
  "created_at": "2026-12-08T15:36:00.567781+00:00",
  "id": 2,
  "in_line": 2,
  "label": "P-2",
  "position": 1,
  "priority_level": "pwd",
  "service": "Priority",
  "service_id": 2,
  "status": "waiting"
}
```

Example: `GET /api/v1/tickets/999`

**404 Not Found**

```json
{
  "status": 404,
  "title": "Not Found"
}
```

---

### POST /api/v1/tickets

Join the queue. `service_id` must be an active service. The priority level comes
from the service (`Priority` → `pwd`).

**Body**

```json
{
  "service_id": 2
}
```

**201 Created** · `Location: /api/v1/tickets/6`

```json
{
  "called_at": null,
  "created_at": "2026-12-08T15:36:00.604254+00:00",
  "id": 6,
  "in_line": 3,
  "label": "P-6",
  "position": 3,
  "priority_level": "pwd",
  "service": "Priority",
  "service_id": 2,
  "status": "waiting"
}
```

**Error: a service that does not exist**

**Body**

```json
{
  "service_id": 999
}
```

**422 Unprocessable**

```json
{
  "errors": {
    "service_id": "No such service."
  },
  "status": 422,
  "title": "Invalid ticket."
}
```

**Error: a body that is not JSON** (for example plain text `hello`)

**400 Bad Request**

```json
{
  "status": 400,
  "title": "Body must be a JSON object."
}
```

---

### PATCH /api/v1/tickets/{id}

Change a ticket's status, following the allowed status changes above. Moving to
`called` sets `called_at`; moving back to `waiting` clears it.

Example: `PATCH /api/v1/tickets/1`

**Body**

```json
{
  "status": "called"
}
```

**200 OK**

```json
{
  "called_at": "2026-12-08T15:36:00.613885+00:00",
  "created_at": "2026-12-08T15:36:00.553235+00:00",
  "id": 1,
  "in_line": null,
  "label": "R-1",
  "position": null,
  "priority_level": "regular",
  "service": "Regular",
  "service_id": 1,
  "status": "called"
}
```

**Error: a change that is not allowed** (`PATCH /api/v1/tickets/3`, ticket R-3 is still waiting, so it cannot be served yet)

**Body**

```json
{
  "status": "served"
}
```

**409 Conflict**

```json
{
  "status": 409,
  "title": "Cannot go from waiting to served."
}
```

**Error: an unknown status** (`PATCH /api/v1/tickets/3`)

**Body**

```json
{
  "status": "done"
}
```

**422 Unprocessable**

```json
{
  "errors": {
    "status": "Must be one of ['called', 'completed', 'left', 'served', 'skipped', 'waiting']."
  },
  "status": 422,
  "title": "Invalid change."
}
```

---

### GET /api/v1/priority-lane

**Our own resource.** The priority lane: waiting `pwd` tickets in serving order
(oldest first), at most 100.

**Query parameters:** `service_id` (optional): only this service.

Example: `GET /api/v1/priority-lane?service_id=2`

**200 OK**

```json
{
  "items": [
    {
      "called_at": null,
      "created_at": "2026-12-08T15:36:00.567781+00:00",
      "id": 2,
      "in_line": 3,
      "label": "P-2",
      "position": 1,
      "priority_level": "pwd",
      "service": "Priority",
      "service_id": 2,
      "status": "waiting"
    },
    {
      "called_at": null,
      "created_at": "2026-12-08T15:36:00.578483+00:00",
      "id": 4,
      "in_line": 3,
      "label": "P-4",
      "position": 2,
      "priority_level": "pwd",
      "service": "Priority",
      "service_id": 2,
      "status": "waiting"
    },
    {
      "called_at": null,
      "created_at": "2026-12-08T15:36:00.604254+00:00",
      "id": 6,
      "in_line": 3,
      "label": "P-6",
      "position": 3,
      "priority_level": "pwd",
      "service": "Priority",
      "service_id": 2,
      "status": "waiting"
    }
  ],
  "total": 3
}
```

Example: `GET /api/v1/priority-lane?service_id=abc`

**400 Bad Request**

```json
{
  "status": 400,
  "title": "service_id must be a whole number."
}
```

An unknown service (`?service_id=99`) returns **404**.

---

### PATCH /api/v1/tickets/{id}/priority

**Our own resource.** After checking the customer's ID at the counter, the clerk sets
the ticket to `regular` or `pwd`. The ticket moves to the matching service (`Regular` or
`Priority`), and the clerk and time are recorded (`verified_by`, `verified_at`). Only
waiting or called tickets can change (otherwise **409**).

Example: `PATCH /api/v1/tickets/3/priority` (R-3 becomes P-3)

**Body**

```json
{
  "priority_level": "pwd"
}
```

**200 OK**

```json
{
  "called_at": null,
  "created_at": "2026-12-08T15:36:00.573616+00:00",
  "id": 3,
  "in_line": 4,
  "label": "P-3",
  "position": 2,
  "priority_level": "pwd",
  "service": "Priority",
  "service_id": 2,
  "status": "waiting"
}
```

**Error: a level that does not exist**

**Body**

```json
{
  "priority_level": "vip"
}
```

**422 Unprocessable**

```json
{
  "errors": {
    "priority_level": "Must be 'regular' or 'pwd'."
  },
  "status": 422,
  "title": "Invalid change."
}
```

---

### DELETE /api/v1/tickets/{id}

Delete a mistaken ticket for good (hard delete).

Example: `DELETE /api/v1/tickets/6`

**204 No Content** (empty body)

Deleting the same ticket again:

**404 Not Found**

```json
{
  "status": 404,
  "title": "Not Found"
}
```

---

### POST /api/v1/services/{id}/call-next

Call the next waiting ticket for a service: PWD first, then the oldest. Uses
`FOR UPDATE SKIP LOCKED`, so two clerks calling at the same moment get two different
tickets. No body.

Example: `POST /api/v1/services/2/call-next`

**200 OK**

```json
{
  "called_at": "2026-12-08T15:36:00.645590+00:00",
  "created_at": "2026-12-08T15:36:00.567781+00:00",
  "id": 2,
  "in_line": null,
  "label": "P-2",
  "position": null,
  "priority_level": "pwd",
  "service": "Priority",
  "service_id": 2,
  "status": "called"
}
```

When nobody is waiting for that service it returns **409**:
`{"status": 409, "title": "No one is waiting for this service."}`.

**Error: no such service** (`POST /api/v1/services/99/call-next`)

**404 Not Found**

```json
{
  "status": 404,
  "title": "Not Found"
}
```
