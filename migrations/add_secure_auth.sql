-- Apply after the existing Flask-Migrate schema is up to date:
-- mysql --host=... --user=... --password campus_reporting < migrations/add_secure_auth.sql
CREATE TABLE IF NOT EXISTS colleges (
    id INT NOT NULL AUTO_INCREMENT,
    college_name VARCHAR(160) NOT NULL,
    college_code VARCHAR(30) NOT NULL,
    official_email VARCHAR(254) NOT NULL,
    phone VARCHAR(30),
    address VARCHAR(1000),
    logo_path VARCHAR(255),
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_colleges_college_code (college_code),
    UNIQUE KEY uq_colleges_official_email (official_email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- This procedure makes the user-table extension safe to re-run on the existing schema.
DELIMITER //
DROP PROCEDURE IF EXISTS add_auth_user_column//
CREATE PROCEDURE add_auth_user_column(IN p_column_name VARCHAR(64), IN p_column_definition VARCHAR(255))
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns c
        WHERE c.table_schema=DATABASE() AND c.table_name='users' AND c.column_name=p_column_name
    ) THEN
        SET @auth_ddl = CONCAT('ALTER TABLE users ADD COLUMN `', p_column_name, '` ', p_column_definition);
        PREPARE auth_stmt FROM @auth_ddl;
        EXECUTE auth_stmt;
        DEALLOCATE PREPARE auth_stmt;
    END IF;
END//
DELIMITER ;

CALL add_auth_user_column('college_id', 'INT NULL');
CALL add_auth_user_column('full_name', 'VARCHAR(100) NULL');
CALL add_auth_user_column('password_hash', 'VARCHAR(255) NULL');
CALL add_auth_user_column('role', 'ENUM(''STUDENT'',''ADMIN'',''WORKER'',''HIGHER_AUTHORITY'') NOT NULL DEFAULT ''STUDENT''');
CALL add_auth_user_column('roll_no', 'VARCHAR(60) NULL');
CALL add_auth_user_column('student_class', 'VARCHAR(100) NULL');
CALL add_auth_user_column('is_email_verified', 'BOOLEAN NOT NULL DEFAULT FALSE');
CALL add_auth_user_column('approval_status', 'ENUM(''PENDING'',''APPROVED'',''REJECTED'',''SUSPENDED'') NOT NULL DEFAULT ''PENDING''');
CALL add_auth_user_column('rejection_reason', 'TEXT NULL');
CALL add_auth_user_column('failed_login_attempts', 'INT NOT NULL DEFAULT 0');
CALL add_auth_user_column('locked_until', 'DATETIME NULL');
CALL add_auth_user_column('last_login_at', 'DATETIME NULL');
CALL add_auth_user_column('created_at', 'DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP');
CALL add_auth_user_column('updated_at', 'DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP');

DROP PROCEDURE add_auth_user_column;

UPDATE users SET full_name=name WHERE full_name IS NULL;
UPDATE users u JOIN roles r ON r.id=u.role_id
SET u.role=CASE LOWER(r.name)
    WHEN 'student' THEN 'STUDENT'
    WHEN 'admin' THEN 'ADMIN'
    WHEN 'worker' THEN 'WORKER'
    WHEN 'higher authority' THEN 'HIGHER_AUTHORITY'
    ELSE u.role
END;

-- Re-run safely if the composite index or relationship already exists.
DELIMITER //
DROP PROCEDURE IF EXISTS add_auth_user_indexes//
CREATE PROCEDURE add_auth_user_indexes()
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.statistics
        WHERE table_schema=DATABASE() AND table_name='users' AND index_name='uq_users_college_roll_no'
    ) THEN
        ALTER TABLE users ADD UNIQUE KEY uq_users_college_roll_no (college_id, roll_no);
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.key_column_usage
        WHERE table_schema=DATABASE() AND table_name='users' AND constraint_name='fk_users_college'
    ) THEN
        ALTER TABLE users ADD CONSTRAINT fk_users_college FOREIGN KEY (college_id) REFERENCES colleges(id);
    END IF;
END//
DELIMITER ;
CALL add_auth_user_indexes();
DROP PROCEDURE add_auth_user_indexes;

CREATE TABLE IF NOT EXISTS auth_tokens (
    id BIGINT NOT NULL AUTO_INCREMENT,
    user_id INT NOT NULL,
    token_hash CHAR(64) NOT NULL,
    purpose ENUM('EMAIL_VERIFY','PASSWORD_RESET') NOT NULL,
    expires_at DATETIME NOT NULL,
    used_at DATETIME,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY ix_auth_tokens_user_purpose (user_id, purpose),
    CONSTRAINT fk_auth_tokens_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS auth_audit_logs (
    id BIGINT NOT NULL AUTO_INCREMENT,
    user_id INT NULL,
    email_attempted VARCHAR(254),
    action VARCHAR(64) NOT NULL,
    ip_address VARCHAR(45),
    user_agent VARCHAR(512),
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY ix_auth_audit_user_created (user_id, created_at),
    CONSTRAINT fk_auth_audit_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
