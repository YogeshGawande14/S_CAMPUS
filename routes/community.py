from datetime import datetime

from flask import Blueprint, abort, g, redirect, render_template, request, url_for

from community_data import add_message, service_notices
from database import db
from db import query
from models import ServiceNotice, Upvote
from routes.portals import preview_student
from routes.reports import flash, report_by_id
from routes.auth import roles_required

community = Blueprint('community', __name__)


@community.get('/student/notices')
@roles_required('STUDENT')
def student_notices():
    _, person = preview_student()
    ended = request.args.get('view') == 'past'
    return render_template('community/notices.html', notices=service_notices(ended),
                           ended=ended, student_view=True, person=person)


@community.get('/college/notices')
@roles_required('ADMIN')
def college_notices():
    ended = request.args.get('view') == 'past'
    return render_template('community/notices.html', notices=service_notices(ended),
                           ended=ended, student_view=False, person=None)


@community.route('/college/notices/new', methods=['GET', 'POST'])
@community.route('/college/notices/<int:notice_id>/edit', methods=['GET', 'POST'])
@roles_required('ADMIN')
def notice_form(notice_id=None):
    notice = db.session.get(ServiceNotice, notice_id) if notice_id else None
    if notice_id and not notice:
        abort(404)
    if notice and notice.ended_at:
        flash('Ended notices cannot be edited.')
        return redirect(url_for('community.college_notices', view='past'))
    reports = query('''SELECT r.id,r.title FROM reports r JOIN users u ON u.id=r.reporter_id
        WHERE u.college_id=%s ORDER BY r.id DESC''', (g.identity['college_id'],))
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        location = request.form.get('location', '').strip()
        details = request.form.get('details', '').strip()
        workaround = request.form.get('workaround', '').strip()
        report_id = request.form.get('report_id', '')
        try:
            starts = datetime.fromisoformat(request.form.get('starts_at', ''))
            expected = datetime.fromisoformat(request.form.get('expected_end_at', ''))
        except ValueError:
            starts = expected = None
        error = None
        if not title or len(title) > 160 or not location or len(location) > 160 or not details:
            error = 'Enter a title, location and details. Title and location can be up to 160 characters.'
        elif len(details) > 5000 or len(workaround) > 2000:
            error = 'Keep details under 5,000 characters and the workaround under 2,000.'
        elif not starts or not expected or expected <= starts:
            error = 'Enter a valid start and a later expected end time.'
        elif report_id and report_id not in {str(r['id']) for r in reports}:
            error = 'Choose an existing related report.'
        if error:
            flash(error)
        else:
            if not notice:
                notice = ServiceNotice(created_by=g.identity['id'])
                db.session.add(notice)
            notice.title, notice.location, notice.details = title, location, details
            notice.workaround = workaround or None
            notice.starts_at, notice.expected_end_at = starts, expected
            notice.report_id = int(report_id) if report_id else None
            db.session.commit()
            flash('Service notice saved.')
            return redirect(url_for('community.college_notices'))
    return render_template('community/notice_form.html', notice=notice, reports=reports)


@community.post('/college/notices/<int:notice_id>/end')
@roles_required('ADMIN')
def end_notice(notice_id):
    notice = db.session.get(ServiceNotice, notice_id)
    if not notice:
        abort(404)
    if not notice.ended_at:
        notice.ended_at = datetime.now()
        db.session.commit()
        flash('Notice ended.')
    return redirect(url_for('community.college_notices'))


@community.post('/student/reports/<int:report_id>/messages')
@roles_required('STUDENT')
def student_message(report_id):
    _, person = preview_student()
    report = report_by_id(report_id)
    following = person and Upvote.query.filter_by(report_id=report_id, user_id=person['id']).first()
    if not person or (report['reporter_id'] != person['id'] and not following):
        abort(404)
    message = request.form.get('message', '').strip()
    if report['status'] == 'Resolved' or not message or len(message) > 2000:
        flash('Add a message of up to 2,000 characters to an open report.')
    else:
        add_message(report, person['id'], message)
        db.session.commit()
        flash('Message added to the report.')
    return redirect(url_for('portals.student_detail', report_id=report_id, student_id=person['id']))


@community.post('/reports/<int:report_id>/messages')
@roles_required('ADMIN', 'WORKER', 'HIGHER_AUTHORITY')
def team_message(report_id):
    report = report_by_id(report_id)
    author = g.identity['id']
    message = request.form.get('message', '').strip()
    if g.identity['role'] == 'WORKER' and not query(
            'SELECT id FROM worker_assignments WHERE report_id=%s AND worker_id=%s AND ended_at IS NULL',
            (report_id, author), one=True):
        abort(404)
    if g.identity['role'] == 'HIGHER_AUTHORITY' and report['status'] != 'Escalated':
        abort(404)
    if report['status'] == 'Resolved' or not message or len(message) > 2000:
        flash('Add a message of up to 2,000 characters to an open report.')
    else:
        add_message(report, author, message)
        db.session.commit()
        flash('Message added to the report.')
    return redirect(url_for('reports.detail', report_id=report_id))
