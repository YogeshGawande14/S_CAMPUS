import click
from datetime import datetime, timedelta

from database import db
from models import (Category, Escalation, Notification, Rating, Report, Role, SlaPolicy,
                    Status, StatusHistory, Subcategory, Upvote, User, WorkerAssignment)

CATALOG = {
    'Electrical': ['Fans', 'Lighting'],
    'Plumbing': ['Water coolers', 'Leaks'],
    'IT and classroom equipment': ['Projectors', 'Computers'],
    'Housekeeping': ['Waste disposal', 'Washrooms'],
    'Civil maintenance': ['Furniture', 'Doors and windows'],
}
LIMITS = {'Low': 120, 'Medium': 72, 'High': 24, 'Critical': 8}

SAMPLE_REPORTS = [
    ('Projector cable loose in Lab 204', 'Projectors', 'Lab 204', 'High', 'Open', True),
    ('Water cooler leaking near B-Wing corridor', 'Water coolers', 'B-Wing corridor', 'High', 'Assigned', True),
    ('Ceiling fan regulator broken in Classroom 302', 'Fans', 'Classroom 302', 'Medium', 'In Progress', False),
    ('Classroom door latch loose', 'Doors and windows', 'Classroom 105', 'Medium', 'Open', False),
    ('Lecture hall lights flickering', 'Lighting', 'Lecture Hall 1', 'High', 'Escalated', True),
    ('Washroom tap running continuously', 'Leaks', 'Ground floor washroom', 'Medium', 'In Progress', True),
    ('Lab computer monitor blank', 'Computers', 'Computer Lab 2', 'High', 'Assigned', False),
    ('Waste bin overflowing near canteen', 'Waste disposal', 'Canteen entrance', 'Low', 'Open', False),
    ('Washroom floor drain blocked', 'Washrooms', 'A-Wing washroom', 'High', 'In Progress', True),
    ('Desk drawer handle loose', 'Furniture', 'Classroom 201', 'Low', 'Resolved', False),
    ('Library window latch jammed', 'Doors and windows', 'Library reading room', 'Medium', 'Resolved', True),
    ('Projector remote not responding', 'Projectors', 'Seminar Hall', 'Medium', 'Open', False),
]


def seed_reports():
    students = [User.query.filter_by(email=email).one() for email in
                ('aditi.patil@example.edu', 'rohan.kale@example.edu')]
    workers = [User.query.filter_by(email=email).one() for email in
               ('ramesh.more@example.edu', 'sanjay.shinde@example.edu')]
    statuses = {s.name: s.id for s in Status.query.all()}
    now = datetime.now()
    added = 0
    for index, (title, sub_name, location, severity, status, late) in enumerate(SAMPLE_REPORTS):
        if Report.query.filter_by(title=title).first():
            continue
        sub = Subcategory.query.filter_by(name=sub_name).one()
        hours = SlaPolicy.query.filter_by(category_id=sub.category_id, severity=severity).one().hours
        age = hours + 12 if status == 'Resolved' else hours + 5 if late else min(8, hours // 2)
        created = now - timedelta(hours=age)
        student, worker = students[index % 2], workers[index % 2]
        report = Report(reporter_id=student.id, subcategory_id=sub.id, status_id=statuses[status],
                        title=title, description=f'{title}. Please check the issue at {location}.',
                        location=location, severity=severity, deadline=created + timedelta(hours=hours),
                        created_at=created, updated_at=now)
        if status == 'Resolved':
            report.resolved_at = created + timedelta(hours=hours + 2 if late else 4)
        db.session.add(report)
        db.session.flush()
        db.session.add(StatusHistory(report_id=report.id, status_id=statuses['Open'], actor_id=student.id,
                                     note='Report submitted', created_at=created))
        if status != 'Open':
            db.session.add(WorkerAssignment(report_id=report.id, worker_id=worker.id,
                                            assigned_at=created + timedelta(minutes=20),
                                            completed_at=report.resolved_at))
            db.session.add(StatusHistory(report_id=report.id, status_id=statuses[status], actor_id=worker.id,
                                         note=f'Report moved to {status}', created_at=report.resolved_at or now))
        if status == 'Escalated':
            db.session.add(Escalation(report_id=report.id, requested_by=student.id,
                                       reason='The deadline has passed and the issue remains open.'))
        if status == 'Resolved':
            db.session.add(Rating(report_id=report.id, user_id=student.id, rating=4))
            db.session.add(Notification(report_id=report.id, user_id=student.id, message=f'Report #{report.id} resolved.'))
        if status == 'Open':
            db.session.add(Upvote(report_id=report.id, user_id=students[(index + 1) % 2].id))
        added += 1
    return added


def register_seed_command(app):
    @app.cli.command('seed-db')
    def seed_db():
        """Add the campus catalog and example records."""
        for name in ['Student', 'Admin', 'Worker', 'Higher Authority']:
            if not Role.query.filter_by(name=name).first():
                db.session.add(Role(name=name))
        for name in ['Open', 'Assigned', 'In Progress', 'Escalated', 'Resolved']:
            if not Status.query.filter_by(name=name).first():
                db.session.add(Status(name=name))
        db.session.flush()
        for name, subcategories in CATALOG.items():
            category = Category.query.filter_by(name=name).first()
            if not category:
                category = Category(name=name)
                db.session.add(category)
                db.session.flush()
            for sub in subcategories:
                if not Subcategory.query.filter_by(category_id=category.id, name=sub).first():
                    db.session.add(Subcategory(category_id=category.id, name=sub))
            for severity, hours in LIMITS.items():
                if not SlaPolicy.query.filter_by(category_id=category.id, severity=severity).first():
                    db.session.add(SlaPolicy(category_id=category.id, severity=severity, hours=hours))
        for name, email, role in [
            ('Aditi Patil', 'aditi.patil@example.edu', 'Student'),
            ('Rohan Kale', 'rohan.kale@example.edu', 'Student'),
            ('Meera Joshi', 'meera.joshi@example.edu', 'Admin'),
            ('Ramesh More', 'ramesh.more@example.edu', 'Worker'),
            ('Sanjay Shinde', 'sanjay.shinde@example.edu', 'Worker'),
            ('Anita Deshmukh', 'anita.deshmukh@example.edu', 'Higher Authority'),
        ]:
            if not User.query.filter_by(email=email).first():
                role_id = Role.query.filter_by(name=role).one().id
                db.session.add(User(name=name, email=email, role_id=role_id))
        db.session.flush()
        added = seed_reports()
        db.session.commit()
        click.echo(f'Campus catalog and example people are ready. Added {added} sample reports.')
