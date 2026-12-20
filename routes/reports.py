from datetime import datetime, timedelta
from collections import Counter
import csv
from io import StringIO
from pathlib import Path
from uuid import uuid4

from flask import Blueprint, Response, abort, current_app, g, jsonify, redirect, render_template, request, send_from_directory, url_for
from flask_mail import Message

from community_data import messages_for, team_authors
from db import execute, get_db, query
from extensions import mail
from routes.auth import roles_required

reports = Blueprint('reports', __name__)
IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}


def severity_levels():
    return [row['severity'] for row in query('SELECT severity FROM sla_policies GROUP BY severity ORDER BY MAX(hours) DESC')]


def policy_hours(subcategory_id, severity):
    row = query("""SELECT p.hours FROM sla_policies p
                   JOIN subcategories s ON s.category_id=p.category_id
                   WHERE s.id=%s AND p.severity=%s""", (subcategory_id, severity), one=True)
    return row['hours'] if row else None


def sla_label(report):
    if report['status'] == 'Resolved':
        return 'Closed'
    hours = (report['deadline'] - datetime.now()).total_seconds() / 3600
    if hours < 0:
        return f'Overdue by {max(1, int(-hours + 0.999))}h'
    return f'{max(1, int(hours + 0.999))}h left'


def flash(message):
    g.notice = message

REPORT_SELECT = """
SELECT r.*, s.name AS status, c.name AS category, sc.name AS subcategory,
       u.name AS reporter, u.email AS reporter_email, u.college_id AS college_id, w.name AS worker,
       a.id AS assignment_id, a.progress_note, a.completed_at, rt.rating, rt.note AS rating_note,
       (SELECT COUNT(*) FROM upvotes v WHERE v.report_id=r.id) AS upvote_count,
       (r.deadline < NOW() AND s.name <> 'Resolved') AS is_overdue
FROM reports r
JOIN statuses s ON s.id = r.status_id
JOIN subcategories sc ON sc.id = r.subcategory_id
JOIN categories c ON c.id = sc.category_id
JOIN users u ON u.id = r.reporter_id
LEFT JOIN worker_assignments a ON a.report_id = r.id AND a.ended_at IS NULL
LEFT JOIN users w ON w.id = a.worker_id
LEFT JOIN ratings rt ON rt.report_id=r.id AND rt.user_id=r.reporter_id
"""


def report_by_id(report_id):
    report = query(REPORT_SELECT + ' WHERE r.id = %s', (report_id,), one=True)
    if not report:
        abort(404)
    if g.get('identity') and g.identity['college_id'] != report.get('college_id'):
        abort(404)
    return report


def status_id(name):
    return query('SELECT id FROM statuses WHERE name = %s', (name,), one=True)['id']


def change_status(report_id, name, note, actor_id=None):
    sid = status_id(name)
    report = query('SELECT title,status_id FROM reports WHERE id=%s', (report_id,), one=True)
    execute('UPDATE reports SET status_id = %s, resolved_at = %s, updated_at=NOW() WHERE id = %s',
            (sid, datetime.now() if name == 'Resolved' else None, report_id))
    execute('INSERT INTO status_history (report_id, status_id, note, actor_id) VALUES (%s,%s,%s,%s)',
            (report_id, sid, note, actor_id))
    if report and report['status_id'] != sid:
        message = f"Report #{report_id}: {report['title']} — {name}"[:255]
        execute("""INSERT INTO notifications (user_id,report_id,message,created_at)
            SELECT recipients.user_id,%s,%s,NOW() FROM (
                SELECT reporter_id AS user_id FROM reports WHERE id=%s
                UNION SELECT user_id FROM upvotes WHERE report_id=%s
            ) AS recipients""", (report_id, message, report_id, report_id))


@reports.get('/')
def index():
    return redirect(url_for('portals.choose'))


def filtered_reports():
    search = request.args.get('q', '').strip()
    status = request.args.get('status', '')
    category = request.args.get('category', '')
    clauses, params = ['u.college_id=%s'], [g.identity['college_id']]
    if search:
        clauses.append('(r.title LIKE %s OR r.location LIKE %s OR CAST(r.id AS CHAR) = %s)')
        params.extend([f'%{search}%', f'%{search}%', search])
    if status == 'Overdue':
        clauses.append("r.deadline < NOW() AND s.name <> 'Resolved'")
    elif status:
        clauses.append('s.name = %s')
        params.append(status)
    if category:
        clauses.append('c.id = %s')
        params.append(category)
    sql = REPORT_SELECT + (' WHERE ' + ' AND '.join(clauses) if clauses else '')
    return query(sql + ' ORDER BY r.created_at DESC, r.id DESC', tuple(params))


@reports.get('/dashboard')
@roles_required('ADMIN')
def dashboard():
    rows = filtered_reports()
    page_size = 10
    pages = max(1, (len(rows) + page_size - 1) // page_size)
    page = min(pages, max(1, request.args.get('page', 1, type=int)))
    counts = query("""SELECT COUNT(*) AS total,
        COALESCE(SUM(s.name <> 'Resolved'),0) AS active,
        COALESCE(SUM(r.deadline < NOW() AND s.name <> 'Resolved'),0) AS overdue,
        COALESCE(SUM(s.name = 'Escalated'),0) AS escalated,
        COALESCE(SUM(s.name = 'Resolved'),0) AS resolved
        FROM reports r JOIN statuses s ON s.id = r.status_id
        JOIN users u ON u.id=r.reporter_id WHERE u.college_id=%s""",
        (g.identity['college_id'],), one=True)
    category_counts = Counter(row['category'] for row in rows)
    status_counts = Counter('Overdue' if row['is_overdue'] and row['status'] != 'Escalated'
                            else row['status'] for row in rows)
    return render_template('dashboard.html', rows=rows[(page - 1) * page_size:page * page_size],
        counts=counts, page=page, pages=pages,
        q=request.args.get('q', ''), selected_status=request.args.get('status', ''),
        selected_category=request.args.get('category', ''),
        category_counts=dict(category_counts), status_counts=dict(status_counts),
        statuses=[row['name'] for row in query('SELECT name FROM statuses ORDER BY id')] + ['Overdue'],
        workers=query("""SELECT u.id,u.name FROM users u JOIN roles r ON r.id=u.role_id
                         WHERE r.name='Worker' AND u.college_id=%s ORDER BY u.name""",
                       (g.identity['college_id'],)),
        categories=query('SELECT * FROM categories ORDER BY name'))


@reports.get('/reports/export.csv')
@roles_required('ADMIN')
def export_csv():
    output = StringIO(newline='')
    writer = csv.writer(output)
    writer.writerow(['ID', 'Title', 'Category', 'Severity', 'Status', 'Deadline', 'Worker'])
    for row in filtered_reports():
        writer.writerow([row['id'], row['title'], row['category'], row['severity'], row['status'],
                         row['deadline'].strftime('%Y-%m-%d %H:%M'), row['worker'] or 'Unassigned'])
    return Response(output.getvalue(), mimetype='text/csv',
                    headers={'Content-Disposition': 'attachment; filename=campus-reports.csv'})


@reports.route('/reports/new', methods=['GET', 'POST'])
@roles_required('STUDENT', 'ADMIN')
def new_report():
    people = query("""SELECT u.* FROM users u JOIN roles r ON r.id = u.role_id
                      WHERE r.name IN ('Student','Admin') AND u.college_id=%s ORDER BY u.name""",
                    (g.identity['college_id'],))
    subs = query("""SELECT sc.*, c.name AS category FROM subcategories sc
                    JOIN categories c ON c.id = sc.category_id ORDER BY c.name, sc.name""")
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        description = request.form.get('description', '').strip()
        location = request.form.get('location', '').strip()
        severity = request.form.get('severity', '')
        reporter = str(g.identity['id']) if g.identity['role'] == 'STUDENT' else request.form.get('reporter_id', '')
        sub = request.form.get('subcategory_id', '')
        upload = request.files.get('image')
        extension = Path(upload.filename).suffix.lower() if upload and upload.filename else ''
        error = None
        if not title or len(title) > 160 or not description or not location or len(location) > 160:
            error = 'Enter a title, description and location. Title and location can be up to 160 characters.'
        elif reporter not in {str(p['id']) for p in people} or sub not in {str(s['id']) for s in subs} or not policy_hours(sub, severity):
            error = 'Choose a reporter, subcategory and severity from the lists.'
        elif extension and extension not in IMAGE_EXTENSIONS or upload and upload.filename and not extension:
            error = 'Choose a JPG, PNG or WebP image.'
        if error:
            flash(error)
        else:
            sid = status_id('Open')
            report_id = execute("""INSERT INTO reports
                (reporter_id, subcategory_id, status_id, title, description, location, severity, deadline)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                (reporter, sub, sid, title, description, location, severity,
                 datetime.now() + timedelta(hours=policy_hours(sub, severity))))
            execute('INSERT INTO status_history (report_id,status_id,note) VALUES (%s,%s,%s)',
                    (report_id, sid, 'Report submitted'))
            if extension:
                filename = uuid4().hex + extension
                upload.save(Path(current_app.config['UPLOAD_FOLDER']) / filename)
                execute('INSERT INTO report_attachments (report_id,filename,photo_kind) VALUES (%s,%s,%s)',
                        (report_id, filename, 'Before'))
            get_db().commit()
            flash('Report submitted.')
            if g.identity['role'] == 'STUDENT':
                return redirect(url_for('portals.student_detail', report_id=report_id, student_id=reporter))
            return redirect(url_for('reports.detail', report_id=report_id))
    selected_student = (next((p for p in people if p['id'] == g.identity['id']), None)
                        if g.identity['role'] == 'STUDENT' else
                        next((p for p in people if str(p['id']) == request.args.get('student_id')), None))
    return render_template('new.html', people=people, subs=subs, severities=severity_levels(), selected_student=selected_student)


@reports.get('/reports/similar')
@roles_required('STUDENT', 'ADMIN')
def similar_reports():
    location = request.args.get('location', '').strip()
    if len(location) < 3 or len(location) > 160:
        return jsonify([])
    rows = query(REPORT_SELECT + """ WHERE LOWER(TRIM(r.location))=LOWER(%s)
        AND s.name <> 'Resolved' AND u.college_id=%s
        ORDER BY upvote_count DESC, r.created_at DESC LIMIT 5""",
        (location, g.identity['college_id']))
    return jsonify([{'id': r['id'], 'title': r['title'], 'status': r['status']} for r in rows])


@reports.get('/reports/<int:report_id>')
@roles_required('ADMIN', 'WORKER', 'HIGHER_AUTHORITY')
def detail(report_id):
    report = report_by_id(report_id)
    if g.identity['role'] == 'WORKER' and not query(
            'SELECT id FROM worker_assignments WHERE report_id=%s AND worker_id=%s AND ended_at IS NULL',
            (report_id, g.identity['id']), one=True):
        abort(404)
    if g.identity['role'] == 'HIGHER_AUTHORITY' and report['status'] != 'Escalated' and not report['is_overdue']:
        abort(404)
    return render_template('detail.html', report=report,
        messages=messages_for(report_id), team_authors=team_authors(report_id),
        workers=query("""SELECT u.* FROM users u JOIN roles r ON r.id=u.role_id
                         WHERE r.name='Worker' AND u.college_id=%s ORDER BY u.name""",
                      (g.identity['college_id'],)),
        reporters=query("""SELECT u.* FROM users u JOIN roles r ON r.id=u.role_id
                           WHERE r.name IN ('Student','Admin') AND u.college_id=%s ORDER BY u.name""",
                        (g.identity['college_id'],)),
        subs=query("""SELECT sc.*, c.name AS category FROM subcategories sc
                      JOIN categories c ON c.id=sc.category_id ORDER BY c.name, sc.name"""),
        severities=severity_levels(),
        images=query('SELECT * FROM report_attachments WHERE report_id=%s', (report_id,)),
        history=query("""SELECT h.*, s.name AS status FROM status_history h
                         JOIN statuses s ON s.id=h.status_id WHERE h.report_id=%s
                         ORDER BY h.created_at DESC, h.id DESC""", (report_id,)),
        escalations=query('SELECT * FROM escalations WHERE report_id=%s ORDER BY id DESC', (report_id,)))


@reports.get('/uploads/<path:filename>')
@roles_required('STUDENT', 'ADMIN', 'WORKER', 'HIGHER_AUTHORITY')
def uploaded_image(filename):
    attachment = query('SELECT report_id FROM report_attachments WHERE filename=%s', (filename,), one=True)
    if not attachment:
        abort(404)
    report = report_by_id(attachment['report_id'])
    if g.identity['role'] == 'WORKER' and not query(
            'SELECT id FROM worker_assignments WHERE report_id=%s AND worker_id=%s AND ended_at IS NULL',
            (report['id'], g.identity['id']), one=True):
        abort(404)
    if g.identity['role'] == 'HIGHER_AUTHORITY' and report['status'] != 'Escalated' and not report['is_overdue']:
        abort(404)
    return send_from_directory(current_app.config['UPLOAD_FOLDER'], filename)


@reports.post('/reports/<int:report_id>/assign')
@roles_required('ADMIN')
def assign(report_id):
    report = report_by_id(report_id)
    worker_id = request.form.get('worker_id', '')
    worker = query("""SELECT u.id FROM users u JOIN roles r ON r.id=u.role_id
                      WHERE u.id=%s AND r.name='Worker' AND u.college_id=%s""",
                      (worker_id, g.identity['college_id']), one=True)
    if not worker or report['status'] == 'Resolved':
        flash('Choose a worker for an unresolved report.')
    else:
        execute('UPDATE worker_assignments SET ended_at=NOW() WHERE report_id=%s AND ended_at IS NULL', (report_id,))
        execute('INSERT INTO worker_assignments (report_id,worker_id) VALUES (%s,%s)', (report_id, worker_id))
        if report['status'] != 'Escalated':
            change_status(report_id, 'Assigned', 'Assigned to worker')
        get_db().commit()
        flash('Worker assigned.')
    return redirect(url_for('reports.detail', report_id=report_id))


@reports.post('/reports/<int:report_id>/categorize')
@roles_required('ADMIN')
def categorize(report_id):
    report = report_by_id(report_id)
    sub = request.form.get('subcategory_id', '')
    severity = request.form.get('severity', '')
    valid_sub = query('SELECT id FROM subcategories WHERE id=%s', (sub,), one=True)
    hours = policy_hours(sub, severity) if valid_sub else None
    if report['status'] == 'Resolved' or not hours:
        flash('Choose a valid category and severity for an unresolved report.')
    else:
        deadline = report['created_at'] + timedelta(hours=hours)
        execute('UPDATE reports SET subcategory_id=%s, severity=%s, deadline=%s, updated_at=NOW() WHERE id=%s',
                (sub, severity, deadline, report_id))
        execute('INSERT INTO status_history (report_id,status_id,note) VALUES (%s,%s,%s)',
                (report_id, report['status_id'], 'Category or severity updated'))
        get_db().commit()
        flash('Classification updated.')
    return redirect(url_for('reports.detail', report_id=report_id))


@reports.post('/reports/<int:report_id>/progress')
@roles_required('WORKER')
def progress(report_id):
    report = report_by_id(report_id)
    note = request.form.get('note', '').strip()
    assignment = query('SELECT id FROM worker_assignments WHERE report_id=%s AND worker_id=%s '
                       'AND ended_at IS NULL', (report_id, g.identity['id']), one=True)
    if not assignment or report['status'] == 'Resolved' or not note:
        flash('An active assignment and progress note are required.')
    else:
        if request.form.get('completed'):
            execute('UPDATE worker_assignments SET progress_note=%s,completed_at=%s WHERE id=%s',
                    (note, datetime.now(), assignment['id']))
            change_status(report_id, 'Resolved', 'Worker completed task: ' + note, g.identity['id'])
        else:
            if report['status'] == 'Assigned':
                change_status(report_id, 'In Progress', 'Worker started work', g.identity['id'])
            execute('UPDATE worker_assignments SET progress_note=%s WHERE id=%s',
                    (note, assignment['id']))
            new_status_id = status_id('In Progress') if report['status'] == 'Assigned' else report['status_id']
            execute('INSERT INTO status_history (report_id,status_id,note,actor_id) VALUES (%s,%s,%s,%s)',
                    (report_id, new_status_id, 'Worker update: ' + note, g.identity['id']))
        get_db().commit()
        flash('Progress recorded.')
    return redirect(url_for('reports.detail', report_id=report_id))


@reports.post('/reports/<int:report_id>/photo')
@roles_required('ADMIN', 'WORKER')
def add_photo(report_id):
    report_by_id(report_id)
    if g.identity['role'] == 'WORKER' and not query(
            'SELECT id FROM worker_assignments WHERE report_id=%s AND worker_id=%s AND ended_at IS NULL',
            (report_id, g.identity['id']), one=True):
        abort(404)
    upload = request.files.get('photo')
    kind = request.form.get('photo_kind')
    extension = Path(upload.filename).suffix.lower() if upload and upload.filename else ''
    if kind not in ('Before', 'After') or extension not in IMAGE_EXTENSIONS:
        flash('Choose a before or after photo in JPG, PNG or WebP format.')
    else:
        filename = uuid4().hex + extension
        upload.save(Path(current_app.config['UPLOAD_FOLDER']) / filename)
        execute('INSERT INTO report_attachments (report_id,filename,photo_kind) VALUES (%s,%s,%s)',
                (report_id, filename, kind))
        get_db().commit()
        flash('Photo added.')
    return redirect(url_for('reports.detail', report_id=report_id))


@reports.post('/reports/<int:report_id>/rating')
@roles_required('ADMIN')
def rate(report_id):
    report = report_by_id(report_id)
    rating = request.form.get('rating', '')
    if report['reporter_id'] != g.identity['id'] or report['status'] != 'Resolved' or rating not in ('1', '2', '3', '4', '5'):
        flash('Choose a rating from 1 to 5 for a resolved report.')
    else:
        execute("""INSERT INTO ratings (report_id,user_id,rating,note,created_at) VALUES (%s,%s,%s,%s,NOW())
                   ON DUPLICATE KEY UPDATE rating=VALUES(rating), note=VALUES(note), created_at=NOW()""",
                (report_id, report['reporter_id'], int(rating), request.form.get('rating_note', '').strip()))
        get_db().commit()
        flash('Rating saved.')
    return redirect(url_for('reports.detail', report_id=report_id))


@reports.post('/reports/<int:report_id>/escalate')
@roles_required('STUDENT')
def escalate(report_id):
    report = report_by_id(report_id)
    reason = request.form.get('reason', '').strip()
    if report['reporter_id'] != g.identity['id'] or report['status'] in ('Resolved', 'Escalated') or not report['is_overdue'] or not reason:
        flash('Only overdue, unresolved reports can be escalated. Add a reason.')
    else:
        execute('INSERT INTO escalations (report_id,requested_by,reason) VALUES (%s,%s,%s)',
                (report_id, g.identity['id'], reason))
        change_status(report_id, 'Escalated', 'Contact Higher Authority', g.identity['id'])
        get_db().commit()
        flash('Sent to Higher Authority.')
    return redirect(url_for('portals.student_detail', report_id=report_id))


@reports.post('/reports/<int:report_id>/review')
@roles_required('HIGHER_AUTHORITY')
def review(report_id):
    report = report_by_id(report_id)
    note = request.form.get('note', '').strip()
    if report['status'] != 'Escalated' or not note:
        flash('An escalated report and review note are required.')
    else:
        execute("""UPDATE escalations SET authority_note=%s, reviewed_by=%s, reviewed_at=NOW()
                   WHERE report_id=%s AND reviewed_at IS NULL""", (note, g.identity['id'], report_id))
        execute('INSERT INTO status_history (report_id,status_id,note) VALUES (%s,%s,%s)',
                (report_id, report['status_id'], 'Authority review: ' + note))
        get_db().commit()
        flash('Review recorded.')
    return redirect(url_for('reports.detail', report_id=report_id))


@reports.post('/reports/<int:report_id>/resolve')
@roles_required('ADMIN')
def resolve(report_id):
    report = report_by_id(report_id)
    if report['status'] == 'Resolved':
        flash('Report is already resolved.')
    else:
        change_status(report_id, 'Resolved', 'Marked resolved')
        get_db().commit()
        flash('Report resolved.')
        if current_app.config['MAIL_ENABLED']:
            try:
                mail.send(Message(
                    subject=f'Report #{report_id} resolved',
                    recipients=[report['reporter_email']],
                    body=f"Report #{report_id}\n{report['title']}\nUpdated status: Resolved"))
            except Exception:
                current_app.logger.exception('Resolution email could not be sent')
                flash('Report saved, but the email could not be sent.')
    return redirect(url_for('reports.detail', report_id=report_id))


@reports.get('/worker')
@roles_required('WORKER')
def worker_tasks():
    worker_id = g.identity['id']
    workers = query("""SELECT u.* FROM users u JOIN roles r ON r.id=u.role_id
                       WHERE r.name='Worker' AND u.id=%s""", (worker_id,))
    rows = query(REPORT_SELECT + ' WHERE a.worker_id=%s ORDER BY r.deadline', (worker_id,))
    return render_template('worker.html', workers=workers, selected=worker_id, rows=rows)


@reports.get('/tracking')
@roles_required('ADMIN')
def tracking():
    people = query("""SELECT u.* FROM users u JOIN roles r ON r.id=u.role_id
                      WHERE r.name IN ('Student','Admin') AND u.college_id=%s ORDER BY u.name""",
                    (g.identity['college_id'],))
    reporter = request.args.get('reporter_id', '')
    if reporter and reporter not in {str(person['id']) for person in people}:
        abort(404)
    rows = query(REPORT_SELECT + ' WHERE r.reporter_id=%s ORDER BY r.created_at DESC',
                 (reporter,)) if reporter else []
    return render_template('tracking.html', people=people, selected=reporter, rows=rows)


@reports.get('/authority/escalations')
@roles_required('HIGHER_AUTHORITY')
def authority_escalations():
    rows = query(REPORT_SELECT + """ WHERE (s.name='Escalated' OR
        (r.deadline<NOW() AND s.name<>'Resolved')) AND u.college_id=%s
        ORDER BY r.deadline ASC, r.id DESC""", (g.identity['college_id'],))
    return render_template('auth/escalations.html', reports=rows)
