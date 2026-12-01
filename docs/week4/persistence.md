# The restart test

1. Create at least **five tickets** across at least two services. Call one, serve one, and let one person leave.

2. 📷 The staff dashboard, and the result of `SELECT id, status, service_id, created_at FROM tickets ORDER BY id;` in psql.

![Dashboard before restart](screenshots/11a.before.dashboard.png)
![Terminal before restart](screenshots/11a.before.terminal.png)

3. Stop Flask with Ctrl+C. Run `docker compose down`. Run `docker compose ps` and see that nothing is running.

4. Run `docker compose up -d`, wait until `docker compose ps` says **healthy**, then start Flask again.

5. 📷 The same dashboard and the same SQL query. Every ticket, status and time must be exactly as before.

![Dashboard after restart](screenshots/11a.after.dashboard.png)
![Terminal after restart](screenshots/11a.after.terminal.png)