from datetime import datetime

from database import db
from db import execute, query
from models import ReportMessage


def notice_state(notice, now=None):
    now = now or datetime.now()
    if notice['ended_at']:
        return 'Cancelled' if notice['ended_at'] < notice['starts_at'] else 'Ended'
    if notice['starts_at'] > now:
        return 'Scheduled'
    if notice['expected_end_at'] < now:
        return 'Update due'
    return 'Active'


def service_notices(ended=False, limit=None):
    condition = 'IS NOT NULL' if ended else 'IS NULL'
    sql = f"""SELECT n.*, u.name AS author, r.title AS report_title FROM service_notices n
        JOIN users u ON u.id=n.created_by LEFT JOIN reports r ON r.id=n.report_id
        WHERE n.ended_at {condition}
        ORDER BY CASE WHEN n.starts_at <= NOW() THEN 0 ELSE 1 END, n.starts_at, n.id"""
    if ended:
        sql = sql.replace('ORDER BY CASE WHEN n.starts_at <= NOW() THEN 0 ELSE 1 END, n.starts_at, n.id',
                          'ORDER BY n.ended_at DESC, n.id DESC')
    if limit:
        sql += ' LIMIT %s'
    rows = query(sql, (limit,) if limit else ())
    now = datetime.now()
    for row in rows:
        row['state'] = notice_state(row, now)
    return rows


def messages_for(report_id):
    return query("""SELECT m.*, u.name AS author, role.name AS role FROM report_messages m
        JOIN users u ON u.id=m.author_id JOIN roles role ON role.id=u.role_id
        WHERE m.report_id=%s ORDER BY m.created_at, m.id""", (report_id,))


def team_authors(report_id):
    return query("""SELECT u.id,u.name,role.name AS role FROM users u JOIN roles role ON role.id=u.role_id
        WHERE role.name='Admin' OR (role.name='Worker' AND EXISTS (
            SELECT 1 FROM worker_assignments a WHERE a.report_id=%s AND a.worker_id=u.id AND a.ended_at IS NULL))
        ORDER BY role.name,u.name""", (report_id,))


def add_message(report, author_id, message):
    db.session.add(ReportMessage(report_id=report['id'], author_id=author_id, message=message))
    db.session.flush()
    notice = f"New conversation update on report #{report['id']}: {report['title']}"[:255]
    execute("""INSERT INTO notifications (user_id,report_id,message,created_at)
        SELECT recipients.user_id,%s,%s,NOW() FROM (
            SELECT reporter_id AS user_id FROM reports WHERE id=%s
            UNION SELECT user_id FROM upvotes WHERE report_id=%s
        ) AS recipients WHERE recipients.user_id <> %s""",
        (report['id'], notice, report['id'], report['id'], author_id))


def recent_messages(college_id):
    return query("""SELECT m.*, u.name AS author, r.title FROM report_messages m
        JOIN users u ON u.id=m.author_id JOIN reports r ON r.id=m.report_id
        JOIN users reporter ON reporter.id=r.reporter_id
        WHERE reporter.college_id=%s
        ORDER BY m.created_at DESC, m.id DESC LIMIT 5""", (college_id,))
