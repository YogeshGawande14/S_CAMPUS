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

CREATE TABLE colleges (
	id INTEGER NOT NULL AUTO_INCREMENT,
	college_name VARCHAR(160) NOT NULL,
	college_code VARCHAR(30) NOT NULL,
	official_email VARCHAR(254) NOT NULL,
	phone VARCHAR(30),
	address VARCHAR(1000),
	logo_path VARCHAR(255),
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
	updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
	PRIMARY KEY (id),
	UNIQUE (college_code),
	UNIQUE (official_email)
);

CREATE TABLE users (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	role_id INTEGER NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	email VARCHAR(254) NOT NULL, 
	phone VARCHAR(20), 
	college_id INTEGER,
	full_name VARCHAR(100),
	password_hash VARCHAR(255),
	role ENUM('STUDENT','ADMIN','WORKER','HIGHER_AUTHORITY') NOT NULL DEFAULT 'STUDENT',
	roll_no VARCHAR(60),
	student_class VARCHAR(100),
	is_email_verified BOOLEAN NOT NULL DEFAULT FALSE,
	approval_status ENUM('PENDING','APPROVED','REJECTED','SUSPENDED') NOT NULL DEFAULT 'PENDING',
	rejection_reason TEXT,
	failed_login_attempts INTEGER NOT NULL DEFAULT 0,
	locked_until DATETIME,
	last_login_at DATETIME,
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
	updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
	PRIMARY KEY (id), 
	FOREIGN KEY(role_id) REFERENCES roles (id), 
	FOREIGN KEY(college_id) REFERENCES colleges (id),
	UNIQUE (college_id, roll_no),
	UNIQUE (email)
);

CREATE TABLE auth_tokens (
	id BIGINT NOT NULL AUTO_INCREMENT,
	user_id INTEGER NOT NULL,
	token_hash CHAR(64) NOT NULL,
	purpose ENUM('EMAIL_VERIFY','PASSWORD_RESET') NOT NULL,
	expires_at DATETIME NOT NULL,
	used_at DATETIME,
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
	PRIMARY KEY (id),
	INDEX ix_auth_tokens_user_purpose (user_id, purpose),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE auth_audit_logs (
	id BIGINT NOT NULL AUTO_INCREMENT,
	user_id INTEGER,
	email_attempted VARCHAR(254),
	action VARCHAR(64) NOT NULL,
	ip_address VARCHAR(45),
	user_agent VARCHAR(512),
	created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
	PRIMARY KEY (id),
	INDEX ix_auth_audit_user_created (user_id, created_at),
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL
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
