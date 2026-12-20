-- Generated from models.py for MySQL. Use Flask-Migrate for existing databases.

CREATE TABLE roles (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	name VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name)
);

CREATE TABLE categories (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	name VARCHAR(80) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name)
);

CREATE TABLE statuses (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	name VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name)
);

CREATE TABLE users (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	role_id INTEGER NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	email VARCHAR(254) NOT NULL, 
	phone VARCHAR(20), 
	PRIMARY KEY (id), 
	FOREIGN KEY(role_id) REFERENCES roles (id), 
	UNIQUE (email)
);

CREATE TABLE subcategories (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	category_id INTEGER NOT NULL, 
	name VARCHAR(80) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (category_id, name), 
	FOREIGN KEY(category_id) REFERENCES categories (id)
);

CREATE TABLE sla_policies (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	category_id INTEGER NOT NULL, 
	severity VARCHAR(12) NOT NULL, 
	hours INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (category_id, severity), 
	FOREIGN KEY(category_id) REFERENCES categories (id)
);

CREATE TABLE reports (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	reporter_id INTEGER NOT NULL, 
	subcategory_id INTEGER NOT NULL, 
	status_id INTEGER NOT NULL, 
	title VARCHAR(160) NOT NULL, 
	description TEXT NOT NULL, 
	location VARCHAR(160) NOT NULL, 
	severity VARCHAR(12) NOT NULL, 
	deadline DATETIME NOT NULL, 
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	resolved_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(reporter_id) REFERENCES users (id), 
	FOREIGN KEY(subcategory_id) REFERENCES subcategories (id), 
	FOREIGN KEY(status_id) REFERENCES statuses (id)
);

CREATE INDEX ix_reports_deadline ON reports (deadline);

CREATE INDEX ix_reports_status_id ON reports (status_id);

CREATE INDEX ix_reports_location ON reports (location);

CREATE TABLE report_attachments (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	report_id INTEGER NOT NULL, 
	uploaded_by INTEGER, 
	filename VARCHAR(255) NOT NULL, 
	photo_kind VARCHAR(12) NOT NULL, 
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	FOREIGN KEY(report_id) REFERENCES reports (id), 
	FOREIGN KEY(uploaded_by) REFERENCES users (id), 
	UNIQUE (filename)
);

CREATE TABLE status_history (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	report_id INTEGER NOT NULL, 
	status_id INTEGER NOT NULL, 
	actor_id INTEGER, 
	note TEXT, 
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	FOREIGN KEY(report_id) REFERENCES reports (id), 
	FOREIGN KEY(status_id) REFERENCES statuses (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE worker_assignments (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	report_id INTEGER NOT NULL, 
	worker_id INTEGER NOT NULL, 
	assigned_by INTEGER, 
	assigned_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	progress_note TEXT, 
	completed_at DATETIME, 
	ended_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(report_id) REFERENCES reports (id), 
	FOREIGN KEY(worker_id) REFERENCES users (id), 
	FOREIGN KEY(assigned_by) REFERENCES users (id)
);

CREATE TABLE escalations (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	report_id INTEGER NOT NULL, 
	requested_by INTEGER NOT NULL, 
	reason TEXT NOT NULL, 
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	authority_note TEXT, 
	reviewed_by INTEGER, 
	reviewed_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(report_id) REFERENCES reports (id), 
	FOREIGN KEY(requested_by) REFERENCES users (id), 
	FOREIGN KEY(reviewed_by) REFERENCES users (id)
);

CREATE TABLE upvotes (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	report_id INTEGER NOT NULL, 
	user_id INTEGER NOT NULL, 
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	UNIQUE (report_id, user_id), 
	FOREIGN KEY(report_id) REFERENCES reports (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE TABLE ratings (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	report_id INTEGER NOT NULL, 
	user_id INTEGER NOT NULL, 
	rating INTEGER NOT NULL, 
	note TEXT, 
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id), 
	UNIQUE (report_id, user_id), 
	FOREIGN KEY(report_id) REFERENCES reports (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE TABLE notifications (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	report_id INTEGER, 
	message VARCHAR(255) NOT NULL, 
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	read_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(report_id) REFERENCES reports (id)
);

CREATE TABLE service_notices (
	id INTEGER NOT NULL AUTO_INCREMENT,
	title VARCHAR(160) NOT NULL,
	location VARCHAR(160) NOT NULL,
	details TEXT NOT NULL,
	workaround TEXT,
	starts_at DATETIME NOT NULL,
	expected_end_at DATETIME NOT NULL,
	ended_at DATETIME,
	report_id INTEGER,
	created_by INTEGER NOT NULL,
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
	updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
	PRIMARY KEY (id),
	FOREIGN KEY (report_id) REFERENCES reports (id),
	FOREIGN KEY (created_by) REFERENCES users (id)
);

CREATE INDEX ix_service_notices_starts_at ON service_notices (starts_at);

CREATE TABLE report_messages (
	id INTEGER NOT NULL AUTO_INCREMENT,
	report_id INTEGER NOT NULL,
	author_id INTEGER NOT NULL,
	message TEXT NOT NULL,
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
	PRIMARY KEY (id),
	FOREIGN KEY (report_id) REFERENCES reports (id),
	FOREIGN KEY (author_id) REFERENCES users (id)
);

CREATE INDEX ix_report_messages_report_id ON report_messages (report_id);
