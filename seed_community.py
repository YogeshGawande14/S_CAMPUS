from datetime import datetime, timedelta

import click

from database import db
from models import Report, ReportMessage, Role, ServiceNotice, User


def register_community_seed(app):
    @app.cli.command('seed-community')
    def seed_community():
        """Add example service notices and a report conversation."""
        admin = User.query.join(Role, User.role_id == Role.id).filter(Role.name == 'Admin').order_by(User.id).first()
        if not admin:
            raise click.ClickException('Run flask seed-db first to create a sample admin.')
        now = datetime.now()
        examples = [
            ('B-Wing water cooler maintenance', 'B-Wing corridor',
             'The water cooler is unavailable while the service team checks the leak.',
             'Use the cooler beside the A-Wing staircase.', now - timedelta(hours=1), now + timedelta(hours=3)),
            ('Lab 204 projector service window', 'Lab 204',
             'The projector will be checked before the next practical session.',
             'Use the display in Lab 205 during the service window.', now + timedelta(days=1), now + timedelta(days=1, hours=2)),
        ]
        added = 0
        for title, location, details, workaround, starts, expected in examples:
            if not ServiceNotice.query.filter_by(title=title).first():
                db.session.add(ServiceNotice(title=title, location=location, details=details, workaround=workaround,
                                             starts_at=starts, expected_end_at=expected, created_by=admin.id))
                added += 1
        report = Report.query.filter_by(title='Projector cable loose in Lab 204').first()
        if report and not ReportMessage.query.filter_by(report_id=report.id).first():
            db.session.add(ReportMessage(report_id=report.id, author_id=admin.id,
                                         message='The technician will check the cable before the next practical session.'))
        db.session.commit()
        click.echo(f'Added {added} sample service notices. Example conversation checked.')
