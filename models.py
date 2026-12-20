from datetime import datetime

from database import db


class Role(db.Model):
    __tablename__ = 'roles'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(40), nullable=False, unique=True)


class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    role_id = db.Column(db.Integer, db.ForeignKey('roles.id'), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(254), nullable=False, unique=True)
    phone = db.Column(db.String(20))


class Category(db.Model):
    __tablename__ = 'categories'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False, unique=True)


class Subcategory(db.Model):
    __tablename__ = 'subcategories'
    __table_args__ = (db.UniqueConstraint('category_id', 'name'),)
    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey('categories.id'), nullable=False)
    name = db.Column(db.String(80), nullable=False)


class Status(db.Model):
    __tablename__ = 'statuses'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(40), nullable=False, unique=True)


class SlaPolicy(db.Model):
    __tablename__ = 'sla_policies'
    __table_args__ = (db.UniqueConstraint('category_id', 'severity'),)
    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey('categories.id'), nullable=False)
    severity = db.Column(db.String(12), nullable=False)
    hours = db.Column(db.Integer, nullable=False)


class Report(db.Model):
    __tablename__ = 'reports'
    id = db.Column(db.Integer, primary_key=True)
    reporter_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    subcategory_id = db.Column(db.Integer, db.ForeignKey('subcategories.id'), nullable=False)
    status_id = db.Column(db.Integer, db.ForeignKey('statuses.id'), nullable=False, index=True)
    title = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, nullable=False)
    location = db.Column(db.String(160), nullable=False, index=True)
    severity = db.Column(db.String(12), nullable=False)
    deadline = db.Column(db.DateTime, nullable=False, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now, server_default=db.text('CURRENT_TIMESTAMP'))
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.now, onupdate=datetime.now,
                           server_default=db.text('CURRENT_TIMESTAMP'))
    resolved_at = db.Column(db.DateTime)


class ReportAttachment(db.Model):
    __tablename__ = 'report_attachments'
    id = db.Column(db.Integer, primary_key=True)
    report_id = db.Column(db.Integer, db.ForeignKey('reports.id'), nullable=False)
    uploaded_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    filename = db.Column(db.String(255), nullable=False, unique=True)
    photo_kind = db.Column(db.String(12), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now, server_default=db.text('CURRENT_TIMESTAMP'))


class StatusHistory(db.Model):
    __tablename__ = 'status_history'
    id = db.Column(db.Integer, primary_key=True)
    report_id = db.Column(db.Integer, db.ForeignKey('reports.id'), nullable=False)
    status_id = db.Column(db.Integer, db.ForeignKey('statuses.id'), nullable=False)
    actor_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    note = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now, server_default=db.text('CURRENT_TIMESTAMP'))


class WorkerAssignment(db.Model):
    __tablename__ = 'worker_assignments'
    id = db.Column(db.Integer, primary_key=True)
    report_id = db.Column(db.Integer, db.ForeignKey('reports.id'), nullable=False)
    worker_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    assigned_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    assigned_at = db.Column(db.DateTime, nullable=False, default=datetime.now, server_default=db.text('CURRENT_TIMESTAMP'))
    progress_note = db.Column(db.Text)
    completed_at = db.Column(db.DateTime)
    ended_at = db.Column(db.DateTime)


class Escalation(db.Model):
    __tablename__ = 'escalations'
    id = db.Column(db.Integer, primary_key=True)
    report_id = db.Column(db.Integer, db.ForeignKey('reports.id'), nullable=False)
    requested_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    reason = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now, server_default=db.text('CURRENT_TIMESTAMP'))
    authority_note = db.Column(db.Text)
    reviewed_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    reviewed_at = db.Column(db.DateTime)


class Upvote(db.Model):
    __tablename__ = 'upvotes'
    __table_args__ = (db.UniqueConstraint('report_id', 'user_id'),)
    id = db.Column(db.Integer, primary_key=True)
    report_id = db.Column(db.Integer, db.ForeignKey('reports.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now, server_default=db.text('CURRENT_TIMESTAMP'))


class Rating(db.Model):
    __tablename__ = 'ratings'
    __table_args__ = (db.UniqueConstraint('report_id', 'user_id'),)
    id = db.Column(db.Integer, primary_key=True)
    report_id = db.Column(db.Integer, db.ForeignKey('reports.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    rating = db.Column(db.Integer, nullable=False)
    note = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now, server_default=db.text('CURRENT_TIMESTAMP'))


class Notification(db.Model):
    __tablename__ = 'notifications'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    report_id = db.Column(db.Integer, db.ForeignKey('reports.id'))
    message = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now, server_default=db.text('CURRENT_TIMESTAMP'))
    read_at = db.Column(db.DateTime)


class ServiceNotice(db.Model):
    __tablename__ = 'service_notices'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    location = db.Column(db.String(160), nullable=False)
    details = db.Column(db.Text, nullable=False)
    workaround = db.Column(db.Text)
    starts_at = db.Column(db.DateTime, nullable=False, index=True)
    expected_end_at = db.Column(db.DateTime, nullable=False)
    ended_at = db.Column(db.DateTime)
    report_id = db.Column(db.Integer, db.ForeignKey('reports.id'))
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now, server_default=db.text('CURRENT_TIMESTAMP'))
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.now, onupdate=datetime.now,
                           server_default=db.text('CURRENT_TIMESTAMP'))


class ReportMessage(db.Model):
    __tablename__ = 'report_messages'
    id = db.Column(db.Integer, primary_key=True)
    report_id = db.Column(db.Integer, db.ForeignKey('reports.id'), nullable=False, index=True)
    author_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now, server_default=db.text('CURRENT_TIMESTAMP'))
