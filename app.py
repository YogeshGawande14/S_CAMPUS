import os
from pathlib import Path
from datetime import timedelta
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from dotenv import load_dotenv
from flask import Flask, g, render_template
from flask_migrate import Migrate
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import check_password_hash, generate_password_hash
from database import db
from extensions import mail

load_dotenv()


def create_app():
    app = Flask(__name__)
    database_url = os.getenv('DATABASE_URL')
    if not database_url:
        raise RuntimeError('Set DATABASE_URL in .env before starting the application.')
    secret_key = os.getenv('SECRET_KEY')
    if not secret_key:
        raise RuntimeError('Set SECRET_KEY in .env before starting the application.')
    app.config.update(
        SECRET_KEY=secret_key,
        SQLALCHEMY_DATABASE_URI=database_url,
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        UPLOAD_FOLDER=str(Path(__file__).parent / 'uploads'),
        MAX_CONTENT_LENGTH=5 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax',
        SESSION_COOKIE_SECURE=os.getenv('SESSION_COOKIE_SECURE', 'false').lower() == 'true',
        PERMANENT_SESSION_LIFETIME=timedelta(minutes=30),
        MAIL_SERVER=os.getenv('MAIL_SERVER', 'localhost'),
        MAIL_PORT=int(os.getenv('MAIL_PORT', '587')),
        MAIL_USE_TLS=os.getenv('MAIL_USE_TLS', 'true').lower() == 'true',
        MAIL_USERNAME=os.getenv('MAIL_USERNAME') or None,
        MAIL_PASSWORD=os.getenv('MAIL_PASSWORD') or None,
        MAIL_DEFAULT_SENDER=os.getenv('MAIL_DEFAULT_SENDER') or None,
        MAIL_ENABLED=os.getenv('MAIL_ENABLED', 'false').lower() == 'true',
        PASSWORD_HASHER=lambda password: generate_password_hash(password, method='scrypt'),
        PASSWORD_CHECKER=check_password_hash,
        DUMMY_PASSWORD_HASH=generate_password_hash('not-a-valid-campus-password', method='scrypt'),
    )
    db.init_app(app)
    import models
    Migrate(app, db)
    from seed_database import register_seed_command
    register_seed_command(app)
    from seed_community import register_community_seed
    register_community_seed(app)
    from import_legacy import register_import_command
    register_import_command(app)
    mail.init_app(app)
    csrf = CSRFProtect()
    csrf.init_app(app)

    from routes.auth import auth, limiter, load_identity
    limiter.init_app(app)
    app.before_request(load_identity)

    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(500)
    def error_page(error):
        messages = {403: 'Access denied', 404: 'Page not found', 500: 'Something went wrong'}
        return render_template('error.html', code=error.code, message=messages[error.code]), error.code

    @app.after_request
    def carry_notice(response):
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        if getattr(g, 'identity', None):
            response.headers['Cache-Control'] = 'no-store'
        message = g.get('notice')
        if message and response.status_code in (302, 303):
            location = urlsplit(response.headers['Location'])
            params = parse_qsl(location.query) + [('notice', message)]
            response.headers['Location'] = urlunsplit(location._replace(query=urlencode(params)))
        return response

    @app.context_processor
    def notices():
        from flask import request
        return {'notice': g.get('notice') or request.args.get('notice')}

    from routes.reports import reports, sla_label
    from routes.portals import portals
    from routes.community import community
    app.jinja_env.filters['sla_label'] = sla_label
    app.register_blueprint(auth)
    app.register_blueprint(reports)
    app.register_blueprint(portals)
    app.register_blueprint(community)
    return app


app = create_app()

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000)
