import sqlite3
from datetime import datetime
from pathlib import Path

import click

from database import db
from models import (Category, Escalation, Rating, Report, ReportAttachment, Role, Status,
                    StatusHistory, Subcategory, User, WorkerAssignment)


def timestamp(value):
    return datetime.fromisoformat(value) if value else None


def register_import_command(app):
    @app.cli.command('import-legacy')
    @click.option('--source', required=True, type=click.Path(exists=True, dir_okay=False))
    def import_legacy(source):
        """Import the previous local SQLite records into an empty report table."""
        if Report.query.first():
            raise click.ClickException('Reports already exist. Import requires an empty reports table.')
        path = Path(source).resolve()
        connection = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)
        connection.row_factory = sqlite3.Row
        try:
            people = {}
            for row in connection.execute('SELECT u.*, r.name AS role FROM users u JOIN roles r ON r.id=u.role_id'):
                role = Role.query.filter_by(name=row['role']).one()
                person = User.query.filter_by(email=row['email']).first()
                if not person:
                    person = User(name=row['name'], email=row['email'], role_id=role.id)
                    db.session.add(person)
                    db.session.flush()
                people[row['id']] = person.id
            subs = {}
            for row in connection.execute("""SELECT s.id,s.name,c.name AS category FROM subcategories s
                                            JOIN categories c ON c.id=s.category_id"""):
                category = Category.query.filter_by(name=row['category']).one()
                subs[row['id']] = Subcategory.query.filter_by(category_id=category.id, name=row['name']).one().id
            statuses = {row['id']: Status.query.filter_by(name=row['name']).one().id
                        for row in connection.execute('SELECT * FROM statuses')}
            reports = {}
            for row in connection.execute('SELECT * FROM reports ORDER BY id'):
                report = Report(reporter_id=people[row['reporter_id']], subcategory_id=subs[row['subcategory_id']],
                    status_id=statuses[row['status_id']], title=row['title'], description=row['description'],
                    location=row['location'], severity=row['severity'], deadline=timestamp(row['deadline']),
                    created_at=timestamp(row['created_at']), updated_at=timestamp(row['updated_at']),
                    resolved_at=timestamp(row['resolved_at']))
                db.session.add(report)
                db.session.flush()
                reports[row['id']] = report.id
                if 'rating' in row.keys() and row['rating']:
                    db.session.add(Rating(report_id=report.id, user_id=people[row['reporter_id']],
                                          rating=row['rating'], note=row['rating_note']))
            for row in connection.execute('SELECT * FROM report_images'):
                db.session.add(ReportAttachment(report_id=reports[row['report_id']], filename=row['filename'],
                                               photo_kind=row['photo_kind']))
            for row in connection.execute('SELECT * FROM assignments'):
                db.session.add(WorkerAssignment(report_id=reports[row['report_id']], worker_id=people[row['worker_id']],
                    assigned_at=timestamp(row['assigned_at']), progress_note=row['progress_note'],
                    completed_at=timestamp(row['completed_at']), ended_at=timestamp(row['ended_at'])))
            for row in connection.execute('SELECT * FROM status_history'):
                db.session.add(StatusHistory(report_id=reports[row['report_id']], status_id=statuses[row['status_id']],
                                            note=row['note'], created_at=timestamp(row['created_at'])))
            for row in connection.execute('SELECT * FROM escalations'):
                db.session.add(Escalation(report_id=reports[row['report_id']], requested_by=people[row['requested_by']],
                    reason=row['reason'], created_at=timestamp(row['created_at']),
                    authority_note=row['authority_note'], reviewed_at=timestamp(row['reviewed_at'])))
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise
        finally:
            connection.close()
        click.echo(f'Imported {len(reports)} reports.')
