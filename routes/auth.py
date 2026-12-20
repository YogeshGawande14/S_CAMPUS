import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta
from functools import wraps
from pathlib import Path
from uuid import uuid4

from flask import (Blueprint, abort, current_app, g, redirect, render_template,
                   request, session, url_for)
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_mail import Message
from PIL import Image, UnidentifiedImageError
from sqlalchemy.exc import IntegrityError
from werkzeug.utils import secure_filename

from db import execute, query
from extensions import mail

auth = Blueprint('auth', __name__)
limiter = Limiter(key_func=get_remote_address, default_limits=[])
ROLES = ('STUDENT', 'ADMIN', 'WORKER', 'HIGHER_AUTHORITY')
LOGO_EXTENSIONS = {'png': 'PNG', 'jpg': 'JPEG', 'jpeg': 'JPEG', 'webp': 'WEBP'}
MAX_LOGO_SIZE = 2 * 1024 * 1024


def _password_is_strong(password):
    return (len(password) >= 8 and re.search(r'[A-Z]', password) and
            re.search(r'[a-z]', password) and re.search(r'\d', password) and
            re.search(r'[^A-Za-z0-9]', password))


def _store_logo(upload):
    safe_name = secure_filename(upload.filename or '')
    extension = Path(safe_name).suffix.lower().lstrip('.')
    if not safe_name or extension not in LOGO_EXTENSIONS:
        raise ValueError('Choose a PNG, JPG or WebP logo.')
    content = upload.stream.read(MAX_LOGO_SIZE + 1)
    upload.stream.seek(0)
    if len(content) > MAX_LOGO_SIZE:
        raise ValueError('The logo must be no larger than 2 MB.')
    try:
        image = Image.open(upload.stream)
        actual_format = image.format
        if image.width * image.height > 20_000_000:
            raise ValueError('The logo dimensions are too large.')
        image.verify()
    except (UnidentifiedImageError, OSError, ValueError):
        raise ValueError('The uploaded file is not a valid image.') from None
    if actual_format != LOGO_EXTENSIONS[extension]:
        raise ValueError('The logo file content does not match its extension.')
    filename = f'{uuid4().hex}-{safe_name}'
    relative = f'uploads/college_logos/{filename}'
    destination = Path(current_app.root_path) / 'static' / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    upload.save(destination)
    return relative, destination


def _token_digest(purpose, token):
    message = f'{purpose}:{token}'.encode()
    return hmac.new(current_app.secret_key.encode(), message, hashlib.sha256).hexdigest()


def _audit(action, email=None, user_id=None):
    execute(
        'INSERT INTO auth_audit_logs (user_id,email_attempted,action,ip_address,user_agent) '
        'VALUES (%s,%s,%s,%s,%s)',
        (user_id, email, action, request.remote_addr, request.user_agent.string[:512]),
    )


def _send_email(recipient, subject, body):
    if not current_app.config['MAIL_ENABLED']:
        raise RuntimeError('Email delivery is disabled; configure SMTP before using email verification.')
    mail.send(Message(subject=subject, recipients=[recipient], body=body))


def _issue_token(user, purpose, value):
    execute(
        'UPDATE auth_tokens SET used_at=NOW() WHERE user_id=%s AND purpose=%s AND used_at IS NULL',
        (user['id'], purpose),
    )
    execute(
        'INSERT INTO auth_tokens (user_id,token_hash,purpose,expires_at) VALUES (%s,%s,%s,%s)',
        (user['id'], _token_digest(purpose, value), purpose, datetime.now() + timedelta(minutes=15)),
    )


def _new_otp():
    return f'{secrets.randbelow(1_000_000):06d}'


def _send_otp(user, purpose, otp):
    label = 'email verification' if purpose == 'EMAIL_VERIFY' else 'password reset'
    _send_email(user['email'], f'CampusDesk {label} code',
                f'Your {label} code is {otp}. It expires in 15 minutes.')


def _college_by_id(college_id):
    return query('SELECT * FROM colleges WHERE id=%s', (college_id,), one=True)


def _role_id(role):
    legacy = {'STUDENT': 'Student', 'ADMIN': 'Admin', 'WORKER': 'Worker',
              'HIGHER_AUTHORITY': 'Higher Authority'}[role]
    row = query('SELECT id FROM roles WHERE LOWER(name)=LOWER(%s)', (legacy,), one=True)
    if row:
        return row['id']
    return execute('INSERT INTO roles (name) VALUES (%s)', (legacy,))


def _insert_user(college_id, name, email, password, role, roll_no=None, student_class=None,
                 verified=False, status='APPROVED'):
    legacy_role_id = _role_id(role)
    return execute(
        'INSERT INTO users '
        '(role_id,name,email,college_id,full_name,password_hash,role,roll_no,student_class,'
        'is_email_verified,approval_status) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)',
        (legacy_role_id, name, email, college_id, name, current_app.config['PASSWORD_HASHER'](password),
         role, roll_no, student_class, verified, status),
    )


def _identity():
    return getattr(g, 'identity', None)


def roles_required(*roles):
    def decorate(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = _identity()
            if not user:
                return redirect(url_for('auth.login', next=request.full_path))
            if user['role'] not in roles:
                abort(403)
            if not user['is_email_verified'] or user['approval_status'] != 'APPROVED':
                return redirect(url_for('auth.account_status'))
            return view(*args, **kwargs)
        return wrapped
    return decorate


def load_identity():
    g.identity = None
    if not session.get('user_id'):
        return
    now = datetime.now().timestamp()
    if now - session.get('last_activity', now) > 30 * 60:
        session.clear()
        return
    user = query(
        'SELECT id,full_name,email,role,college_id,is_email_verified,approval_status '
        'FROM users WHERE id=%s',
        (session['user_id'],), one=True,
    )
    if (not user or user['role'] != session.get('role') or
            user['college_id'] != session.get('college_id')):
        session.clear()
        return
    session['last_activity'] = now
    g.identity = user


@auth.app_context_processor
def auth_context():
    user = _identity()
    return {'current_user': user, 'current_college': _college_by_id(user['college_id']) if user else None}


@auth.get('/login')
@auth.post('/login')
@limiter.limit('5 per minute')
def login():
    if _identity():
        return redirect(url_for('auth.home'))
    error = None
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        user = query('SELECT * FROM users WHERE email=%s', (email,), one=True)
        now = datetime.now()
        hash_to_check = (user['password_hash'] if user and user['password_hash']
                         else current_app.config['DUMMY_PASSWORD_HASH'])
        password_matches = current_app.config['PASSWORD_CHECKER'](password, hash_to_check)
        valid = bool(user and user['password_hash'] and password_matches)
        if user and user['locked_until'] and user['locked_until'] > now:
            _audit('LOGIN_LOCKED', email, user['id'])
            error = 'This account is temporarily locked. Try again after the lock expires.'
        elif not valid:
            if user:
                execute("""UPDATE users SET
                    locked_until=CASE WHEN failed_login_attempts+1>=5
                        THEN DATE_ADD(NOW(), INTERVAL 15 MINUTE) ELSE locked_until END,
                    failed_login_attempts=CASE WHEN failed_login_attempts+1>=5
                        THEN 0 ELSE failed_login_attempts+1 END
                    WHERE id=%s""", (user['id'],))
            _audit('LOGIN_FAILED', email, user['id'] if user else None)
            error = 'Email or password is incorrect.'
        elif not user['is_email_verified']:
            _audit('LOGIN_UNVERIFIED', email, user['id'])
            error = 'Verify your email before signing in.'
        elif user['approval_status'] != 'APPROVED':
            _audit('LOGIN_NOT_APPROVED', email, user['id'])
            session['status_user_id'] = user['id']
            from db import get_db
            get_db().commit()
            return redirect(url_for('auth.account_status'))
        else:
            execute('UPDATE users SET failed_login_attempts=0,locked_until=NULL,last_login_at=NOW() WHERE id=%s',
                    (user['id'],))
            _audit('LOGIN_SUCCESS', email, user['id'])
            from db import get_db
            get_db().commit()
            session.clear()
            session.permanent = True
            session['user_id'] = user['id']
            session['role'] = user['role']
            session['college_id'] = user['college_id']
            session['last_activity'] = now.timestamp()
            target = request.args.get('next', '')
            if target.startswith('/') and not target.startswith('//'):
                return redirect(target)
            return redirect(url_for('auth.home'))
        from db import get_db
        get_db().commit()
    return render_template('auth/login.html', error=error,
                           colleges=query('SELECT id,college_name,logo_path FROM colleges ORDER BY college_name'))


@auth.post('/logout')
def logout():
    if _identity():
        _audit('LOGOUT', g.identity['email'], g.identity['id'])
        from db import get_db
        get_db().commit()
    session.clear()
    return redirect(url_for('auth.login'))


@auth.get('/auth/status')
def account_status():
    user_id = session.get('status_user_id') or session.get('user_id')
    user = query('SELECT full_name,email,approval_status,rejection_reason,is_email_verified '
                 'FROM users WHERE id=%s', (user_id,), one=True) if user_id else None
    return render_template('auth/status.html', account=user)


@auth.get('/auth/register')
@auth.post('/auth/register')
@limiter.limit('3 per hour')
def student_register():
    colleges = query('SELECT id,college_name FROM colleges ORDER BY college_name')
    error = None
    if request.method == 'POST':
        name = request.form.get('full_name', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        college_id = request.form.get('college_id', type=int)
        student_class = request.form.get('student_class', '').strip()
        roll_no = request.form.get('roll_no', '').strip()
        if not name or len(name) > 100 or not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
            error = 'Enter a valid name and email address.'
        elif not college_id or not _college_by_id(college_id):
            error = 'Select a registered college.'
        elif not student_class or len(student_class) > 100 or not roll_no or len(roll_no) > 60:
            error = 'Enter your class and roll number / college ID.'
        elif not _password_is_strong(password):
            error = 'Password must be at least 8 characters and include uppercase, lowercase, a number and a special character.'
        elif password != request.form.get('confirm_password'):
            error = 'Passwords do not match.'
        elif query('SELECT id FROM users WHERE email=%s OR (college_id=%s AND roll_no=%s)',
                   (email, college_id, roll_no), one=True):
            error = 'That email or roll number is already registered.'
        else:
            try:
                user_id = _insert_user(college_id, name, email, password, 'STUDENT',
                                       roll_no, student_class, False, 'PENDING')
                user = query('SELECT id,email FROM users WHERE id=%s', (user_id,), one=True)
                otp = _new_otp()
                _issue_token(user, 'EMAIL_VERIFY', otp)
                _audit('STUDENT_REGISTERED', email, user_id)
                from db import get_db
                get_db().commit()
                try:
                    _send_otp(user, 'EMAIL_VERIFY', otp)
                except Exception:
                    current_app.logger.exception('Student verification email could not be sent')
                    error = 'Your account was created, but the verification email could not be sent. Use resend code after configuring email.'
                if not error:
                    session['verify_email'] = email
                    return redirect(url_for('auth.verify_email'))
            except IntegrityError:
                from db import get_db
                get_db().rollback()
                error = 'That email or roll number is already registered.'
    return render_template('auth/register.html', colleges=colleges, error=error)


@auth.get('/auth/verify')
@auth.post('/auth/verify')
@limiter.limit('5 per minute')
def verify_email():
    email = session.get('verify_email') or request.args.get('email', '').strip().lower()
    error = None
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        otp = request.form.get('otp', '').strip()
        token = query(
            'SELECT t.id,t.token_hash FROM auth_tokens t JOIN users u ON u.id=t.user_id '
            'WHERE u.email=%s AND t.purpose=%s AND t.used_at IS NULL AND t.expires_at>NOW() '
            'ORDER BY t.id DESC LIMIT 1', (email, 'EMAIL_VERIFY'), one=True)
        if not token or not hmac.compare_digest(token['token_hash'], _token_digest('EMAIL_VERIFY', otp)):
            _audit('EMAIL_VERIFY_FAILED', email)
            error = 'The code is invalid or expired.'
        else:
            execute('UPDATE auth_tokens SET used_at=NOW() WHERE id=%s', (token['id'],))
            execute('UPDATE users SET is_email_verified=TRUE WHERE email=%s', (email,))
            _audit('EMAIL_VERIFIED', email)
            from db import get_db
            get_db().commit()
            session.pop('verify_email', None)
            return redirect(url_for('auth.login', verified='1'))
    return render_template('auth/verify.html', email=email, error=error)


@auth.post('/auth/resend-verification')
@limiter.limit('3 per hour')
def resend_verification():
    email = request.form.get('email', '').strip().lower()
    user = query('SELECT id,email,is_email_verified FROM users WHERE email=%s', (email,), one=True)
    if user and not user['is_email_verified']:
        recent = query('SELECT expires_at FROM auth_tokens WHERE user_id=%s AND purpose=%s '
                       'ORDER BY id DESC LIMIT 1', (user['id'], 'EMAIL_VERIFY'), one=True)
        if recent and recent['expires_at'] > datetime.now() + timedelta(minutes=13):
            return render_template('auth/verify.html', email=email,
                                   error='Please wait before requesting another code.')
        otp = _new_otp()
        _issue_token(user, 'EMAIL_VERIFY', otp)
        from db import get_db
        get_db().commit()
        try:
            _send_otp(user, 'EMAIL_VERIFY', otp)
        except Exception:
            current_app.logger.exception('Verification email could not be resent')
    session['verify_email'] = email
    return redirect(url_for('auth.verify_email'))


@auth.get('/auth/forgot-password')
@auth.post('/auth/forgot-password')
@limiter.limit('3 per hour')
def forgot_password():
    message = None
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        user = query('SELECT id,email FROM users WHERE email=%s', (email,), one=True)
        if user:
            otp = _new_otp()
            _issue_token(user, 'PASSWORD_RESET', otp)
            from db import get_db
            get_db().commit()
            try:
                _send_otp(user, 'PASSWORD_RESET', otp)
                session['reset_email'] = email
            except Exception:
                current_app.logger.exception('Password reset email could not be sent')
        message = 'If the account exists, a reset code has been sent.'
    return render_template('auth/forgot_password.html', message=message)


@auth.get('/auth/reset-password')
@auth.post('/auth/reset-password')
@limiter.limit('5 per minute')
def reset_password():
    error = None
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        otp = request.form.get('otp', '').strip()
        password = request.form.get('password', '')
        token = query(
            'SELECT t.id,t.token_hash,u.id AS user_id FROM auth_tokens t JOIN users u ON u.id=t.user_id '
            'WHERE u.email=%s AND t.purpose=%s AND t.used_at IS NULL AND t.expires_at>NOW() '
            'ORDER BY t.id DESC LIMIT 1', (email, 'PASSWORD_RESET'), one=True)
        if not token or not hmac.compare_digest(token['token_hash'], _token_digest('PASSWORD_RESET', otp)):
            error = 'The code is invalid or expired.'
        elif not _password_is_strong(password):
            error = 'Password must be at least 8 characters and include uppercase, lowercase, a number and a special character.'
        elif password != request.form.get('confirm_password'):
            error = 'Passwords do not match.'
        else:
            execute('UPDATE auth_tokens SET used_at=NOW() WHERE id=%s', (token['id'],))
            execute('UPDATE users SET password_hash=%s,failed_login_attempts=0,locked_until=NULL WHERE id=%s',
                    (current_app.config['PASSWORD_HASHER'](password), token['user_id']))
            _audit('PASSWORD_RESET', email, token['user_id'])
            from db import get_db
            get_db().commit()
            session.clear()
            return redirect(url_for('auth.login', reset='1'))
    return render_template('auth/reset_password.html', error=error, email=session.get('reset_email', ''))


@auth.get('/home')
@roles_required(*ROLES)
def home():
    role_destinations = {
        'STUDENT': 'portals.student',
        'ADMIN': 'portals.college',
        'WORKER': 'reports.worker_tasks',
        'HIGHER_AUTHORITY': 'reports.authority_escalations',
    }
    return redirect(url_for(role_destinations[g.identity['role']]))


@auth.get('/admin/students')
@roles_required('ADMIN')
def student_approvals():
    search = request.args.get('q', '').strip()
    status = request.args.get('status', 'PENDING')
    clauses = ['college_id=%s']
    params = [g.identity['college_id']]
    if status in ('PENDING', 'APPROVED', 'REJECTED', 'SUSPENDED'):
        clauses.append('approval_status=%s')
        params.append(status)
    if search:
        clauses.append('(full_name LIKE %s OR student_class LIKE %s OR roll_no LIKE %s)')
        params.extend([f'%{search}%'] * 3)
    students = query(
        'SELECT id,full_name,email,student_class,roll_no,is_email_verified,approval_status,rejection_reason '
        'FROM users WHERE role=%s AND ' + ' AND '.join(clauses) + ' ORDER BY created_at DESC',
        tuple(['STUDENT'] + params),
    )
    return render_template('auth/approvals.html', students=students, search=search, status=status)


def _notify_student(user, status, reason=''):
    subject = f'CampusDesk account {status.lower()}'
    body = f'Hello {user["full_name"]}, your student account was {status.lower()}.'
    if reason:
        body += f'\nReason: {reason}'
    try:
        _send_email(user['email'], subject, body)
    except Exception:
        current_app.logger.exception('Student approval email could not be sent')
        g.notice = 'Account status saved, but the notification email could not be sent.'


@auth.post('/admin/students/<int:user_id>/status')
@roles_required('ADMIN')
def update_student_status(user_id):
    status = request.form.get('status', '')
    reason = request.form.get('reason', '').strip()
    if status not in ('APPROVED', 'REJECTED', 'SUSPENDED') or (status == 'REJECTED' and not reason):
        abort(400)
    user = query('SELECT id,full_name,email,is_email_verified FROM users WHERE id=%s AND college_id=%s AND role=%s',
                 (user_id, g.identity['college_id'], 'STUDENT'), one=True)
    if not user:
        abort(404)
    if status == 'APPROVED' and not user['is_email_verified']:
        g.notice = 'Students must verify their email before approval.'
        return redirect(url_for('auth.student_approvals'))
    execute('UPDATE users SET approval_status=%s,rejection_reason=%s WHERE id=%s',
            (status, reason if status == 'REJECTED' else None, user_id))
    _audit(f'STUDENT_{status}', user['email'], user_id)
    from db import get_db
    get_db().commit()
    if status in ('APPROVED', 'REJECTED'):
        _notify_student(user, status, reason)
    return redirect(url_for('auth.student_approvals'))


@auth.post('/admin/students/bulk-status')
@roles_required('ADMIN')
def bulk_student_status():
    status = request.form.get('status', '')
    reason = request.form.get('reason', '').strip()
    ids = list(dict.fromkeys(request.form.getlist('student_ids', type=int)))
    if status not in ('APPROVED', 'REJECTED', 'SUSPENDED') or (status == 'REJECTED' and not reason):
        abort(400)
    for user_id in ids:
        user = query('SELECT id,full_name,email,is_email_verified FROM users WHERE id=%s AND college_id=%s AND role=%s',
                     (user_id, g.identity['college_id'], 'STUDENT'), one=True)
        if not user:
            continue
        if status == 'APPROVED' and not user['is_email_verified']:
            continue
        execute('UPDATE users SET approval_status=%s,rejection_reason=%s WHERE id=%s',
                (status, reason if status == 'REJECTED' else None, user_id))
        _audit(f'STUDENT_{status}', user['email'], user_id)
        if status in ('APPROVED', 'REJECTED'):
            _notify_student(user, status, reason)
    from db import get_db
    get_db().commit()
    return redirect(url_for('auth.student_approvals'))


@auth.get('/admin/accounts')
@auth.post('/admin/accounts')
@limiter.limit('10 per hour')
@roles_required('ADMIN')
def create_staff_account():
    error = None
    if request.method == 'POST':
        name = request.form.get('full_name', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        role = request.form.get('role', '')
        if role not in ('WORKER', 'HIGHER_AUTHORITY'):
            error = 'Choose a permitted staff role.'
        elif not name or not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
            error = 'Enter a valid name and email.'
        elif not _password_is_strong(password):
            error = 'Password must be at least 8 characters and include uppercase, lowercase, a number and a special character.'
        elif query('SELECT id FROM users WHERE email=%s', (email,), one=True):
            error = 'That email is already registered.'
        else:
            try:
                user_id = _insert_user(g.identity['college_id'], name, email, password, role,
                                       verified=True, status='APPROVED')
                _audit('STAFF_ACCOUNT_CREATED', email, user_id)
                from db import get_db
                get_db().commit()
                g.notice = 'Staff account created.'
                return redirect(url_for('auth.create_staff_account'))
            except IntegrityError:
                from db import get_db
                get_db().rollback()
                error = 'That email is already registered.'
    accounts = query('SELECT id,full_name,email,role FROM users WHERE college_id=%s AND role IN (%s,%s) '
                     'ORDER BY role,full_name',
                     (g.identity['college_id'], 'WORKER', 'HIGHER_AUTHORITY'))
    return render_template('auth/accounts.html', error=error, accounts=accounts)


@auth.get('/college/register')
@auth.post('/college/register')
@limiter.limit('3 per hour')
def college_register():
    error = None
    if request.method == 'POST':
        name = request.form.get('college_name', '').strip()
        code = request.form.get('college_code', '').strip().upper()
        email = request.form.get('official_email', '').strip().lower()
        phone = request.form.get('phone', '').strip()
        address = request.form.get('address', '').strip()
        admin_name = request.form.get('admin_name', '').strip()
        password = request.form.get('password', '')
        upload = request.files.get('logo')
        if not name or len(name) > 160 or not re.fullmatch(r'[A-Z0-9-]{2,30}', code):
            error = 'Enter a college name and a code of 2-30 letters, numbers or hyphens.'
        elif not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email) or not admin_name:
            error = 'Enter a valid official email and administrator name.'
        elif not _password_is_strong(password):
            error = 'Password must be at least 8 characters and include uppercase, lowercase, a number and a special character.'
        elif password != request.form.get('confirm_password'):
            error = 'Passwords do not match.'
        elif not upload or not upload.filename:
            error = 'Choose a PNG, JPG or WebP logo.'
        elif query('SELECT id FROM colleges WHERE college_code=%s OR official_email=%s',
                   (code, email), one=True):
            error = 'That college code or official email is already registered.'
        if not error:
            try:
                relative, destination = _store_logo(upload)
            except ValueError as exc:
                error = str(exc)
        if not error:
            try:
                college_id = execute(
                    'INSERT INTO colleges (college_name,college_code,official_email,phone,address,logo_path) '
                    'VALUES (%s,%s,%s,%s,%s,%s)',
                    (name, code, email, phone or None, address or None, relative))
                _insert_user(college_id, admin_name, email, password, 'ADMIN', verified=True, status='APPROVED')
                _audit('COLLEGE_REGISTERED', email)
                from db import get_db
                get_db().commit()
                return redirect(url_for('auth.login', registered='1'))
            except IntegrityError:
                from db import get_db
                get_db().rollback()
                destination.unlink(missing_ok=True)
                error = 'That college or administrator email is already registered.'
    return render_template('auth/college_register.html', error=error)


@auth.get('/college/profile')
@auth.post('/college/profile')
@roles_required('ADMIN')
def college_profile():
    college = _college_by_id(g.identity['college_id'])
    if request.method == 'POST':
        name = request.form.get('college_name', '').strip()
        code = request.form.get('college_code', '').strip().upper()
        email = request.form.get('official_email', '').strip().lower()
        phone = request.form.get('phone', '').strip()
        address = request.form.get('address', '').strip()
        upload = request.files.get('logo')
        logo_path = college['logo_path']
        new_logo = None
        error = None
        if not name or len(name) > 160 or not re.fullmatch(r'[A-Z0-9-]{2,30}', code):
            error = 'Enter a college name and a code of 2-30 letters, numbers or hyphens.'
        elif not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
            error = 'Enter a valid official email.'
        elif query('SELECT id FROM colleges WHERE id<>%s AND (college_code=%s OR official_email=%s)',
                   (college['id'], code, email), one=True):
            error = 'That college code or official email is already registered.'
        elif query('SELECT id FROM users WHERE email=%s AND id<>%s',
                   (email, g.identity['id']), one=True):
            error = 'That email is already used by another account.'
        elif upload and upload.filename:
            try:
                new_logo, destination = _store_logo(upload)
                logo_path = new_logo
            except ValueError as exc:
                error = str(exc)
        if not error:
            execute('UPDATE colleges SET college_name=%s,college_code=%s,official_email=%s,phone=%s,'
                    'address=%s,logo_path=%s,updated_at=NOW() WHERE id=%s',
                    (name, code, email, phone or None, address or None, logo_path, college['id']))
            execute('UPDATE users SET email=%s,updated_at=NOW() WHERE id=%s',
                    (email, g.identity['id']))
            _audit('COLLEGE_PROFILE_UPDATED', email, g.identity['id'])
            from db import get_db
            try:
                get_db().commit()
            except IntegrityError:
                get_db().rollback()
                if new_logo:
                    destination.unlink(missing_ok=True)
                error = 'The college profile could not be saved because the code or email is already in use.'
            if not error:
                g.notice = 'College profile updated.'
                return redirect(url_for('auth.college_profile'))
        return render_template('auth/college_profile.html', college=college, error=error)
    return render_template('auth/college_profile.html', college=college, error=None)
