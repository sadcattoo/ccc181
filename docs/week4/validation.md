# Validation

| Rule | Layer | How I tested it | What happened |
|------|-------|-----------------|---------------|
| Service must be provided | Flask | curl -i -X POST http://localhost:5000/tickets -d "user_id=1" (no `service_id`) | 400, nothing saved |
| Service must exist and be active | Flask | curl -i -X POST http://localhost:5000/tickets -d "user_id=1" -d "service_id=999" | 400, nothing saved |
| Priority must be `regular` or `pwd` | Flask | curl -i -X POST http://localhost:5000/tickets -d "user_id=1" -d "service_id=1" -d "priority_level=vip" | 400, nothing saved |
| Service must exist | Database (FOREIGN KEY) | `INSERT INTO tickets (user_id, service_id) VALUES (1, 999);` in psql | `ERROR:  insert or update on table "tickets" violates foreign key constraint "tickets_service_id_fkey"` |
| Service name must be unique | Database (UNIQUE) | `INSERT INTO services (name, avg_minutes) VALUES ('Cashier', 5);` run twice in psql | `ERROR:  duplicate key value violates unique constraint "services_name_key"` |
| Average minutes must be greater than 0 | Database (CHECK) | `INSERT INTO services (name, avg_minutes) VALUES ('Registrar', 0);` in psql | `ERROR:  new row for relation "services" violates check constraint "ck_services_avg_minutes"` |
| Ticket priority must be `regular` or `pwd` | Database (CHECK) | `INSERT INTO tickets (user_id, service_id, priority_level) VALUES (1, 1, 'vip');` in psql | `ERROR:  new row for relation "tickets" violates check constraint "ck_tickets_priority_level"` |
| User role must be `customer` or `clerk` | Database (CHECK) | `INSERT INTO users (role) VALUES ('admin');` in psql | `ERROR:  new row for relation "users" violates check constraint "ck_users_role"` |
| User must have a role | Database (NOT NULL) | `INSERT INTO users (role) VALUES (NULL);` in psql | `ERROR:  null value in column "role" of relation "users" violates not-null constraint` |
| Service must have an average time | Database (NOT NULL) | `INSERT INTO services (name) VALUES ('Cashier 2');` in psql | `ERROR:  null value in column "avg_minutes" of relation "services" violates not-null constraint` |
| A service with tickets cannot be deleted | Database (RESTRICT) | `DELETE FROM services WHERE id = 1;` in psql, where service 1 already has tickets | `ERROR:  update or delete on table "services" violates foreign key constraint "tickets_service_id_fkey" on table "tickets"` |
| A user with tickets cannot be deleted | Database (RESTRICT) | `DELETE FROM users WHERE id = 1;` in psql, where user 1 already has tickets | `ERROR:  update or delete on table "users" violates foreign key constraint "tickets_user_id_fkey" on table "tickets"` |