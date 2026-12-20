from datetime import datetime, timedelta

from flask import Blueprint, abort, g, redirect, render_template, request, url_for

from community_data import messages_for, recent_messages, service_notices
from database import db
from db import execute, query
from models import Rating, Upvote
from routes.reports import REPORT_SELECT, change_status, flash, policy_hours, report_by_id
from routes.auth import roles_required

portals = Blueprint('portals', __name__)


def preview_student():
    identity = g.get('identity')
    if not identity or identity['role'] != 'STUDENT':
        return [], None
    person = dict(identity)
    person['name'] = person['full_name']
    return [person], person


@portals.app_context_processor
def student_navigation():
    if not (request.path.startswith('/student') or
            (request.endpoint == 'reports.new_report' and request.args.get('student_id'))):
        return {}
    _, person = preview_student()
    if not person:
        return {'student_nav_id': None, 'unread_count': 0}
    unread = query('SELECT COUNT(*) AS total FROM notifications WHERE user_id=%s AND read_at IS NULL',
                   (person['id'],), one=True)['total']
    return {'student_nav_id': person['id'], 'unread_count': unread}


@portals.get('/portals')
def choose():
    return render_template('portals/choose.html')


@portals.get('/student')
@roles_required('STUDENT')
def student():
    students, person = preview_student()
    tab = request.args.get('tab', 'reports')
    if tab not in ('reports', 'issues'):
        tab = 'reports'
    own = query(REPORT_SELECT + ' WHERE r.reporter_id=%s ORDER BY r.created_at DESC, r.id DESC',
                (person['id'],)) if person else []
    counts = {
        'active': sum(row['status'] != 'Resolved' for row in own),
        'overdue': sum(bool(row['is_overdue']) for row in own),
        'resolved': sum(row['status'] == 'Resolved' for row in own),
    }
    issues, voted = [], set()
    if tab == 'issues':
        search = request.args.get('q', '').strip()
        sql = REPORT_SELECT + " WHERE s.name <> 'Resolved' AND u.college_id=%s"
        params = [g.identity['college_id']]
        if search:
            sql += ' AND (r.title LIKE %s OR r.location LIKE %s)'
            params.extend([f'%{search}%', f'%{search}%'])
        issues = query(sql + ' ORDER BY upvote_count DESC, is_overdue DESC, r.deadline LIMIT 50', tuple(params))
        if person:
            voted = {row['report_id'] for row in query('SELECT report_id FROM upvotes WHERE user_id=%s', (person['id'],))}
    return render_template('portals/student.html', students=students, person=person, tab=tab,
                           own=own, counts=counts, issues=issues, voted=voted, q=request.args.get('q', ''),
                           notices=service_notices(limit=3))


@portals.post('/student/issues/<int:report_id>/upvote')
@roles_required('STUDENT')
def upvote(report_id):
    _, person = preview_student()
    if not person:
        abort(404)
    report = report_by_id(report_id)
    if report['reporter_id'] == person['id']:
        flash('This student already reported the issue.')
    elif report['status'] == 'Resolved':
        flash('This issue is already resolved.')
    elif not Upvote.query.filter_by(report_id=report_id, user_id=person['id']).first():
        db.session.add(Upvote(report_id=report_id, user_id=person['id']))
        db.session.commit()
        flash('Your support was recorded.')
    else:
        flash('This student has already upvoted the issue.')
    return redirect(url_for('portals.student', student_id=person['id'], tab='issues'))


@portals.get('/student/reports/<int:report_id>')
@roles_required('STUDENT')
def student_detail(report_id):
    students, person = preview_student()
    if not person:
        abort(404)
    report = report_by_id(report_id)
    following = bool(Upvote.query.filter_by(report_id=report_id, user_id=person['id']).first())
    if report['reporter_id'] != person['id'] and report['status'] == 'Resolved' and not following:
        notified = query('SELECT id FROM notifications WHERE report_id=%s AND user_id=%s LIMIT 1',
                         (report_id, person['id']), one=True)
        if not notified:
            abort(404)
    history = query("""SELECT h.*, s.name AS status, u.name AS actor FROM status_history h
                       JOIN statuses s ON s.id=h.status_id LEFT JOIN users u ON u.id=h.actor_id WHERE h.report_id=%s
                       ORDER BY h.created_at DESC, h.id DESC""", (report_id,))
    images = query('SELECT * FROM report_attachments WHERE report_id=%s', (report_id,))
    can_reopen = bool(report['reporter_id'] == person['id'] and report['status'] == 'Resolved'
                      and report['resolved_at'] and datetime.now() <= report['resolved_at'] + timedelta(hours=48))
    return render_template('portals/student_detail.html', report=report, person=person, history=history,
                           images=images, can_reopen=can_reopen, following=following, messages=messages_for(report_id))


@portals.get('/student/followed')
@roles_required('STUDENT')
def followed():
    _, person = preview_student()
    rows = query(REPORT_SELECT + """ JOIN upvotes follow ON follow.report_id=r.id
        WHERE follow.user_id=%s AND u.college_id=%s ORDER BY r.updated_at DESC, r.id DESC""",
        (person['id'], g.identity['college_id'])) if person else []
    return render_template('portals/followed.html', person=person, rows=rows)


@portals.post('/student/issues/<int:report_id>/unfollow')
@roles_required('STUDENT')
def unfollow(report_id):
    _, person = preview_student()
    if not person:
        abort(404)
    execute('DELETE FROM upvotes WHERE report_id=%s AND user_id=%s', (report_id, person['id']))
    db.session.commit()
    flash('Issue removed from followed issues.')
    return redirect(url_for('portals.followed', student_id=person['id']))


@portals.get('/student/notifications')
@roles_required('STUDENT')
def notifications():
    _, person = preview_student()
    rows = query("""SELECT n.*, r.title FROM notifications n LEFT JOIN reports r ON r.id=n.report_id
                    WHERE n.user_id=%s ORDER BY n.created_at DESC, n.id DESC LIMIT 100""",
                 (person['id'],)) if person else []
    return render_template('portals/notifications.html', person=person, rows=rows)


@portals.post('/student/notifications/read-all')
@roles_required('STUDENT')
def read_all():
    _, person = preview_student()
    if not person:
        abort(404)
    execute('UPDATE notifications SET read_at=NOW() WHERE user_id=%s AND read_at IS NULL', (person['id'],))
    db.session.commit()
    flash('Notifications marked as read.')
    return redirect(url_for('portals.notifications', student_id=person['id']))


@portals.post('/student/notifications/<int:notification_id>/open')
@roles_required('STUDENT')
def open_notification(notification_id):
    _, person = preview_student()
    if not person:
        abort(404)
    row = query('SELECT report_id FROM notifications WHERE id=%s AND user_id=%s',
                (notification_id, person['id']), one=True)
    if not row:
        abort(404)
    execute('UPDATE notifications SET read_at=COALESCE(read_at,NOW()) WHERE id=%s', (notification_id,))
    db.session.commit()
    if row['report_id']:
        return redirect(url_for('portals.student_detail', report_id=row['report_id'], student_id=person['id']))
    return redirect(url_for('portals.notifications', student_id=person['id']))


@portals.post('/student/reports/<int:report_id>/rating')
@roles_required('STUDENT')
def student_rating(report_id):
    _, person = preview_student()
    report = report_by_id(report_id)
    value = request.form.get('rating', '')
    if not person or report['reporter_id'] != person['id'] or report['status'] != 'Resolved' or value not in ('1', '2', '3', '4', '5'):
        flash('Choose a rating from 1 to 5 for your resolved report.')
    else:
        rating = Rating.query.filter_by(report_id=report_id, user_id=person['id']).first()
        if rating is None:
            rating = Rating(report_id=report_id, user_id=person['id'])
            db.session.add(rating)
        rating.rating = int(value)
        rating.note = request.form.get('rating_note', '').strip()
        db.session.commit()
        flash('Rating saved.')
    return redirect(url_for('portals.student_detail', report_id=report_id, student_id=person['id'] if person else None))


@portals.post('/student/reports/<int:report_id>/escalate')
@roles_required('STUDENT')
def student_escalate(report_id):
    _, person = preview_student()
    report = report_by_id(report_id)
    reason = request.form.get('reason', '').strip()
    if person and report['reporter_id'] == person['id'] and report['is_overdue'] and report['status'] != 'Escalated' and reason:
        execute('INSERT INTO escalations (report_id,requested_by,reason) VALUES (%s,%s,%s)',
                (report_id, person['id'], reason))
        change_status(report_id, 'Escalated', 'Contact Higher Authority: ' + reason, person['id'])
        db.session.commit()
        flash('Escalation recorded.')
    else:
        flash('An overdue report and a reason are required.')
    return redirect(url_for('portals.student_detail', report_id=report_id, student_id=person['id'] if person else None))


@portals.post('/student/reports/<int:report_id>/reopen')
@roles_required('STUDENT')
def reopen(report_id):
    _, person = preview_student()
    report = report_by_id(report_id)
    note = request.form.get('note', '').strip()
    in_window = report['resolved_at'] and datetime.now() <= report['resolved_at'] + timedelta(hours=48)
    if not person or report['reporter_id'] != person['id'] or report['status'] != 'Resolved' or not in_window or not note:
        flash('Only a recently resolved report can be reopened. Add a reason.')
    else:
        hours = policy_hours(report['subcategory_id'], report['severity'])
        if not hours:
            flash('No SLA policy is configured for this report.')
        else:
            execute('UPDATE worker_assignments SET ended_at=NOW() WHERE report_id=%s AND ended_at IS NULL', (report_id,))
            execute('UPDATE reports SET deadline=%s WHERE id=%s', (datetime.now() + timedelta(hours=hours), report_id))
            change_status(report_id, 'Open', 'Reopened: ' + note, person['id'])
            db.session.commit()
            flash('Report reopened with a new deadline.')
    return redirect(url_for('portals.student_detail', report_id=report_id, student_id=person['id'] if person else None))


@portals.get('/college')
@roles_required('ADMIN')
def college():
    counts = query("""SELECT COUNT(*) AS total,
        COALESCE(SUM(s.name <> 'Resolved'),0) AS active,
        COALESCE(SUM(r.deadline < NOW() AND s.name <> 'Resolved'),0) AS overdue,
        COALESCE(SUM(s.name = 'Escalated'),0) AS escalated,
        COALESCE(SUM(s.name = 'Resolved'),0) AS resolved,
        COALESCE(SUM(s.name = 'Resolved' AND r.resolved_at <= r.deadline),0) AS on_time,
        COALESCE(SUM(s.name <> 'Resolved' AND r.deadline >= NOW()
                     AND r.deadline < DATE_ADD(NOW(), INTERVAL 24 HOUR)),0) AS due_soon
        FROM reports r JOIN statuses s ON s.id=r.status_id
        JOIN users reporter ON reporter.id=r.reporter_id WHERE reporter.college_id=%s""",
        (g.identity['college_id'],), one=True)
    resolved = int(counts['resolved'])
    compliance = round(int(counts['on_time']) * 100 / resolved) if resolved else None
    queue = query(REPORT_SELECT + """ WHERE s.name <> 'Resolved' AND u.college_id=%s
                  ORDER BY is_overdue DESC, r.deadline ASC LIMIT 6""", (g.identity['college_id'],))
    workload = query("""SELECT u.id,u.name,COUNT(r.id) AS active
        FROM users u JOIN roles role ON role.id=u.role_id
        LEFT JOIN worker_assignments a ON a.worker_id=u.id AND a.ended_at IS NULL
        LEFT JOIN reports r ON r.id=a.report_id
          AND r.status_id <> (SELECT id FROM statuses WHERE name='Resolved')
        WHERE role.name='Worker' AND u.college_id=%s GROUP BY u.id,u.name ORDER BY active DESC,u.name""",
        (g.identity['college_id'],))
    workers = query("""SELECT u.id,u.name FROM users u JOIN roles r ON r.id=u.role_id
                       WHERE r.name='Worker' AND u.college_id=%s ORDER BY u.name""",
                    (g.identity['college_id'],))
    locations = query("""SELECT MIN(TRIM(r.location)) AS location, COUNT(*) AS total,
        SUM(s.name <> 'Resolved') AS active,
        SUM(r.deadline < NOW() AND s.name <> 'Resolved') AS overdue
        FROM reports r JOIN statuses s ON s.id=r.status_id
        JOIN users reporter ON reporter.id=r.reporter_id WHERE reporter.college_id=%s
        GROUP BY LOWER(TRIM(r.location)) ORDER BY total DESC, overdue DESC, location LIMIT 5""",
        (g.identity['college_id'],))
    due_soon = query(REPORT_SELECT + """ WHERE s.name <> 'Resolved' AND u.college_id=%s
        AND r.deadline >= NOW() AND r.deadline < DATE_ADD(NOW(), INTERVAL 24 HOUR)
        ORDER BY r.deadline LIMIT 5""", (g.identity['college_id'],))
    return render_template('portals/college.html', counts=counts, compliance=compliance, queue=queue,
                           workload=workload, workers=workers, locations=locations, due_soon=due_soon,
                           notices=service_notices(limit=3),
                           recent_messages=recent_messages(g.identity['college_id']))
