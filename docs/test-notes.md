# Workflow test notes

## Automated checks

The unittest suite covers dashboard filtering, tracking, worker task views, report submission, classification, assignment, progress completion, escalation, authority review and resolution. Tests use an in-memory SQLite fixture with the Flask routes.

## Local MySQL and email checks

1. Import `schema.sql` into a fresh MySQL installation and start the application.
2. Confirm the three seeded reports appear and the water cooler report is marked Overdue.
3. Submit a report with a photo and reopen it from report tracking.
4. Assign a worker, record a progress update and mark the task completed.
5. Escalate the overdue report, save an authority review, then resolve it.
6. With a test SMTP mailbox configured, verify that the resolution message includes the report ID, title and status.

Registration, login, session management and role permissions remain outside this demonstration build.
