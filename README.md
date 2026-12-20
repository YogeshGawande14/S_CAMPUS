# Smart Campus Problem Reporting System

The Flask application stores campus reports and workflow data in MySQL through SQLAlchemy and PyMySQL.

The student and college portals are **unrestricted previews**. A visitor can switch sample students and open college actions. Use fictional data only. There is no sign-in, role enforcement or institute isolation.

## Portals

Open `http://127.0.0.1:5000` to choose a workspace.

- `/student` shows a selected sample student's reports, ratings and reopening options. Campus issues can be searched and upvoted.
- `/student/followed` lists issues the selected student upvoted. Status changes appear in `/student/notifications`, where updates can be opened or marked as read.
- `/college` shows the priority queue, deadline compliance, worker workloads, most reported locations and reports due in the next 24 hours. Open a report to assign workers, update progress or resolve it.
- Service notices show planned or active disruptions, expected restoration times and alternative arrangements. Publish, edit or close them from `/college/notices`; students can read them at `/student/notices`.
- Report details include a conversation for the reporter, students who upvoted the issue, and the college team. New messages notify the reporter and followers.
- `/dashboard` provides report filters, analytics and CSV export.

## Setup

1. Install Python 3.11+ and MySQL 8, then open a terminal in this folder.
2. Create the Python environment and install dependencies.

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   Copy-Item .env.example .env
   ```

3. Set `DATABASE_URL` in `.env` to the MySQL SQLAlchemy URL using the `mysql+pymysql` driver. For email, set `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USE_TLS`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_DEFAULT_SENDER` and `MAIL_ENABLED`. Leave `MAIL_ENABLED` false when SMTP is unavailable.
4. Initialize the database and add sample records.

   ```powershell
   python init_mysql.py
   $env:FLASK_APP = 'app'
   flask db upgrade
   flask seed-db
   flask seed-community
   python app.py
   ```

The seed command adds missing catalog entries, sample people and reports. Existing reports with the same title are left unchanged. Deadlines on newly seeded reports are relative to the time of seeding.

`flask seed-community` adds example service notices and a conversation for the sample projector report. It leaves existing notices and conversations in place. An unclosed notice whose expected restoration time has passed is marked **Update due** until the college team edits or closes it.

For an existing database, apply migrations before starting the app. Keep `uploads/` with the project to retain report photos.

## Checks

With `DATABASE_URL` configured, run `python -m unittest discover -s tests -v`. Workflow tests roll back their changes.
