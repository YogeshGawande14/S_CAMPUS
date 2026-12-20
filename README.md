# Smart Campus Problem Reporting System

The Flask application stores campus reports and workflow data in MySQL through SQLAlchemy and PyMySQL.

The application uses authenticated `STUDENT`, `ADMIN`, `WORKER`, and `HIGHER_AUTHORITY` roles. Students verify their email and wait for college approval. College administrators register their institution, manage its profile and logo, approve students, and create staff accounts. Existing sample user records are not login accounts.

## Portals

Open `http://127.0.0.1:5000` to register a college, register as a student, or sign in.

- `/student` shows the signed-in student's reports, ratings and reopening options. Campus issues can be searched and upvoted.
- `/student/followed` lists issues the signed-in student upvoted. Status changes appear in `/student/notifications`.
- `/college` shows the administrator's college priority queue, deadline compliance and worker workloads. Administrators can assign work and manage reports.
- `/admin/students` is the student approval queue; `/admin/accounts` creates workers and higher-authority accounts.
- `/authority/escalations` lists overdue problems for higher-authority review.
- Service notices show planned or active disruptions, expected restoration times and alternative arrangements. Publish, edit or close them from `/college/notices`; students can read them at `/student/notices`.
- Report details include a conversation for the reporter, students who upvoted the issue, and the college team. New messages notify the reporter and followers.
- `/dashboard` provides report filters, analytics and CSV export.

## Setup

1. Install Python 3.11+ and MySQL 8, then open a terminal in this folder.
2. Create the Python environment and install dependencies.

   ```sh
   python -m venv .venv
   . .venv/bin/activate
   python -m pip install -r requirements.txt
   cp .env.example .env
   ```

3. Generate a unique `SECRET_KEY` with `python -c 'import secrets; print(secrets.token_hex(32))'`, then set it and `DATABASE_URL` in `.env`. Configure SMTP (`MAIL_SERVER`, `MAIL_PORT`, `MAIL_USE_TLS`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_DEFAULT_SENDER`); set `MAIL_ENABLED=true` to enable verification and notification emails. Set `SESSION_COOKIE_SECURE=true` when serving over HTTPS.
4. Initialize the database, apply the additive authentication migration, and start the app.

   ```sh
   python init_mysql.py
   export FLASK_APP=app
   flask db upgrade
   flask seed-db
   flask seed-community
   mysql --host=127.0.0.1 --user=YOUR_USER --password campus_reporting < migrations/add_secure_auth.sql
   python app.py
   ```

The secure-auth SQL migration is additive and safe to re-run; it preserves existing report tables and adds auth/college fields and tables. Run it after `flask db upgrade` on both fresh and existing databases. The seed command adds the report categories and example records; seeded example users have no password credentials and cannot sign in.

`flask seed-community` adds example service notices and a conversation for the sample projector report. It leaves existing notices and conversations in place. An unclosed notice whose expected restoration time has passed is marked **Update due** until the college team edits or closes it.

Keep `uploads/` and `static/uploads/college_logos/` with the project to retain report photos and college logos. College registration requires SMTP to be configured before students can complete email verification.

On an existing single-college installation, legacy users intentionally remain unassigned (`college_id IS NULL`) until the operator explicitly links them to the registered college. After registration, the operator can associate known legacy data with that college using:

```sql
UPDATE users
SET college_id = (SELECT id FROM colleges WHERE college_code = 'YOUR_COLLEGE_CODE')
WHERE college_id IS NULL;
```

Legacy rows have no password hashes and cannot sign in; do not set or store plaintext passwords when provisioning replacement accounts.

## Checks

With `DATABASE_URL` configured, run `python -m unittest discover -s tests -v`. Workflow tests roll back their changes.
