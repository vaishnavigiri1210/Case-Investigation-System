CREATE DATABASE IF NOT EXISTS `case-system`
CHARACTER SET utf8mb4
COLLATE utf8mb4_unicode_ci;

USE `case-system`;

-- =============================================================
-- TABLE 1: STATIONS
-- Stores police station information.
-- =============================================================

CREATE TABLE IF NOT EXISTS stations (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    station_code VARCHAR(30) NOT NULL UNIQUE,
    station_name VARCHAR(150) NOT NULL,

    district VARCHAR(100) NOT NULL,
    state VARCHAR(100) NOT NULL DEFAULT 'Maharashtra',

    address TEXT,
    contact_number VARCHAR(20),
    email VARCHAR(150),

    is_active BOOLEAN NOT NULL DEFAULT TRUE,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    INDEX idx_station_district (district),
    INDEX idx_station_active (is_active)
) ENGINE=InnoDB;


-- =============================================================
-- TABLE 2: USERS
-- Role-based authentication and authorization.
--
-- Roles:
-- ADMIN
-- STATION_OFFICER
-- INVESTIGATOR
--
-- Passwords must be stored as secure hashes, never plain text.
-- =============================================================

CREATE TABLE IF NOT EXISTS users (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    station_id BIGINT UNSIGNED NULL,

    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(150) NOT NULL UNIQUE,

    password_hash VARCHAR(255) NOT NULL,

    badge_number VARCHAR(50) UNIQUE,

    role ENUM(
        'ADMIN',
        'STATION_OFFICER',
        'INVESTIGATOR'
    ) NOT NULL DEFAULT 'INVESTIGATOR',

    phone_number VARCHAR(20),

    is_active BOOLEAN NOT NULL DEFAULT TRUE,

    failed_login_attempts INT UNSIGNED NOT NULL DEFAULT 0,
    locked_until DATETIME NULL,
    last_login DATETIME NULL,

    created_by BIGINT UNSIGNED NULL,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT fk_users_station
        FOREIGN KEY (station_id)
        REFERENCES stations(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,

    CONSTRAINT fk_users_created_by
        FOREIGN KEY (created_by)
        REFERENCES users(id)
        ON UPDATE CASCADE
        ON DELETE SET NULL,

    INDEX idx_users_station (station_id),
    INDEX idx_users_role (role),
    INDEX idx_users_active (is_active)
) ENGINE=InnoDB;


-- =============================================================
-- TABLE 3: REFRESH TOKENS
-- Supports session renewal and logout/revocation.
-- Store only a hash of the refresh token.
-- =============================================================

CREATE TABLE IF NOT EXISTS refresh_tokens (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    user_id BIGINT UNSIGNED NOT NULL,

    token_hash VARCHAR(255) NOT NULL UNIQUE,

    expires_at DATETIME NOT NULL,
    revoked_at DATETIME NULL,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_refresh_tokens_user
        FOREIGN KEY (user_id)
        REFERENCES users(id)
        ON UPDATE CASCADE
        ON DELETE CASCADE,

    INDEX idx_refresh_user (user_id),
    INDEX idx_refresh_expiry (expires_at)
) ENGINE=InnoDB;


-- =============================================================
-- TABLE 4: FIRS
-- Main First Information Report records.
-- =============================================================

CREATE TABLE IF NOT EXISTS firs (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    fir_number VARCHAR(50) NOT NULL,

    station_id BIGINT UNSIGNED NOT NULL,
    registered_by BIGINT UNSIGNED NOT NULL,

    title VARCHAR(200) NOT NULL,
    description TEXT NOT NULL,

    incident_type VARCHAR(100) NOT NULL,

    incident_date DATETIME NOT NULL,
    incident_location VARCHAR(255) NOT NULL,

    city VARCHAR(100),
    district VARCHAR(100),
    state VARCHAR(100) DEFAULT 'Maharashtra',

    latitude DECIMAL(10,7) NULL,
    longitude DECIMAL(10,7) NULL,

    modus_operandi TEXT,

    status ENUM(
        'REGISTERED',
        'UNDER_INVESTIGATION',
        'PENDING',
        'SOLVED',
        'CLOSED'
    ) NOT NULL DEFAULT 'REGISTERED',

    priority ENUM(
        'LOW',
        'MEDIUM',
        'HIGH',
        'CRITICAL'
    ) NOT NULL DEFAULT 'MEDIUM',

    remarks TEXT,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT uq_fir_station_number
        UNIQUE (station_id, fir_number),

    CONSTRAINT fk_firs_station
        FOREIGN KEY (station_id)
        REFERENCES stations(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,

    CONSTRAINT fk_firs_registered_by
        FOREIGN KEY (registered_by)
        REFERENCES users(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,

    INDEX idx_firs_number (fir_number),
    INDEX idx_firs_station (station_id),
    INDEX idx_firs_incident_date (incident_date),
    INDEX idx_firs_incident_type (incident_type),
    INDEX idx_firs_status (status),
    INDEX idx_firs_priority (priority),
    INDEX idx_firs_city (city)
) ENGINE=InnoDB;


-- =============================================================
-- TABLE 5: PERSONS
-- Stores people mentioned in FIRs.
-- A person record does not mean that the person is guilty.
-- =============================================================

CREATE TABLE IF NOT EXISTS persons (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    full_name VARCHAR(150) NOT NULL,
    alias_name VARCHAR(150),

    age INT UNSIGNED NULL,
    gender VARCHAR(30),

    contact_number VARCHAR(20),
    email VARCHAR(150),

    address TEXT,

    identification_reference VARCHAR(100),
    description TEXT,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    INDEX idx_person_name (full_name),
    INDEX idx_person_alias (alias_name),
    INDEX idx_person_contact (contact_number)
) ENGINE=InnoDB;


-- =============================================================
-- TABLE 6: FIR_PERSONS
-- Many-to-many relationship between FIRs and persons.
-- =============================================================

CREATE TABLE IF NOT EXISTS fir_persons (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    fir_id BIGINT UNSIGNED NOT NULL,
    person_id BIGINT UNSIGNED NOT NULL,

    person_role ENUM(
        'COMPLAINANT',
        'VICTIM',
        'WITNESS',
        'SUSPECT',
        'OTHER'
    ) NOT NULL DEFAULT 'OTHER',

    remarks TEXT,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_fir_person_role
        UNIQUE (fir_id, person_id, person_role),

    CONSTRAINT fk_fir_persons_fir
        FOREIGN KEY (fir_id)
        REFERENCES firs(id)
        ON UPDATE CASCADE
        ON DELETE CASCADE,

    CONSTRAINT fk_fir_persons_person
        FOREIGN KEY (person_id)
        REFERENCES persons(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,

    INDEX idx_fir_persons_person (person_id),
    INDEX idx_fir_persons_role (person_role)
) ENGINE=InnoDB;


-- =============================================================
-- TABLE 7: VEHICLES
-- Stores vehicle details associated with investigations.
-- =============================================================

CREATE TABLE IF NOT EXISTS vehicles (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    registration_number VARCHAR(30) NOT NULL,

    vehicle_type VARCHAR(60),
    brand VARCHAR(100),
    model VARCHAR(100),
    color VARCHAR(50),

    description TEXT,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    INDEX idx_vehicle_registration (registration_number),
    INDEX idx_vehicle_type (vehicle_type)
) ENGINE=InnoDB;


-- =============================================================
-- TABLE 8: FIR_VEHICLES
-- Many-to-many relationship between FIRs and vehicles.
-- =============================================================

CREATE TABLE IF NOT EXISTS fir_vehicles (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    fir_id BIGINT UNSIGNED NOT NULL,
    vehicle_id BIGINT UNSIGNED NOT NULL,

    remarks TEXT,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_fir_vehicle
        UNIQUE (fir_id, vehicle_id),

    CONSTRAINT fk_fir_vehicles_fir
        FOREIGN KEY (fir_id)
        REFERENCES firs(id)
        ON UPDATE CASCADE
        ON DELETE CASCADE,

    CONSTRAINT fk_fir_vehicles_vehicle
        FOREIGN KEY (vehicle_id)
        REFERENCES vehicles(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,

    INDEX idx_fir_vehicles_vehicle (vehicle_id)
) ENGINE=InnoDB;


-- =============================================================
-- TABLE 9: EVIDENCE
-- Stores uploaded evidence metadata.
-- Actual files remain in backend/uploads/evidence/.
-- =============================================================

CREATE TABLE IF NOT EXISTS evidence (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    fir_id BIGINT UNSIGNED NOT NULL,
    uploaded_by BIGINT UNSIGNED NOT NULL,

    evidence_title VARCHAR(200) NOT NULL,

    evidence_type ENUM(
        'IMAGE',
        'VIDEO',
        'DOCUMENT',
        'AUDIO',
        'OTHER'
    ) NOT NULL DEFAULT 'OTHER',

    original_filename VARCHAR(255) NOT NULL,
    stored_filename VARCHAR(255) NOT NULL,
    file_path VARCHAR(500) NOT NULL,

    mime_type VARCHAR(150),
    file_size BIGINT UNSIGNED,

    file_hash VARCHAR(128),

    description TEXT,

    uploaded_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_evidence_fir
        FOREIGN KEY (fir_id)
        REFERENCES firs(id)
        ON UPDATE CASCADE
        ON DELETE CASCADE,

    CONSTRAINT fk_evidence_user
        FOREIGN KEY (uploaded_by)
        REFERENCES users(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,

    INDEX idx_evidence_fir (fir_id),
    INDEX idx_evidence_type (evidence_type),
    INDEX idx_evidence_hash (file_hash)
) ENGINE=InnoDB;


-- =============================================================
-- TABLE 10: CASE_LINKS
-- Stores possible links between two FIRs.
--
-- math_score and ml_score are separate.
-- Scores are investigative suggestions, not proof of guilt.
-- =============================================================


-- =============================================================
-- TABLE 12: AUDIT_LOGS
-- Records important user activities for accountability.
-- =============================================================

CREATE TABLE IF NOT EXISTS audit_logs (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    user_id BIGINT UNSIGNED NULL,

    action VARCHAR(100) NOT NULL,
    entity_type VARCHAR(100),
    entity_id BIGINT UNSIGNED NULL,

    description TEXT,

    ip_address VARCHAR(45),
    user_agent VARCHAR(500),

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_audit_user
        FOREIGN KEY (user_id)
        REFERENCES users(id)
        ON UPDATE CASCADE
        ON DELETE SET NULL,

    INDEX idx_audit_user (user_id),
    INDEX idx_audit_action (action),
    INDEX idx_audit_entity (entity_type, entity_id),
    INDEX idx_audit_created (created_at)
) ENGINE=InnoDB;


-- =============================================================
-- END OF DATABASE SCHEMA
-- =============================================================

-- Verify that all tables have been created.

USE `case-system`;

CREATE TABLE IF NOT EXISTS case_links (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    fir_id_1 BIGINT UNSIGNED NOT NULL,
    fir_id_2 BIGINT UNSIGNED NOT NULL,

    math_score DECIMAL(7,4) NULL,
    ml_score DECIMAL(7,4) NULL,
    final_review_score DECIMAL(7,4) NULL,

    matched_attributes JSON NULL,
    different_attributes JSON NULL,
    missing_attributes JSON NULL,

    explanation TEXT,
    ml_model_version VARCHAR(100),

    review_status ENUM(
        'PENDING',
        'ACCEPTED',
        'REJECTED',
        'NEEDS_MORE_INFORMATION'
    ) NOT NULL DEFAULT 'PENDING',

    reviewed_by BIGINT UNSIGNED NULL,
    reviewed_at DATETIME NULL,
    review_remarks TEXT,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT uq_case_link_pair
        UNIQUE (fir_id_1, fir_id_2),

    CONSTRAINT chk_math_score
        CHECK (
            math_score IS NULL OR
            (math_score >= 0 AND math_score <= 1)
        ),

    CONSTRAINT chk_ml_score
        CHECK (
            ml_score IS NULL OR
            (ml_score >= 0 AND ml_score <= 1)
        ),

    CONSTRAINT chk_final_review_score
        CHECK (
            final_review_score IS NULL OR
            (final_review_score >= 0 AND final_review_score <= 1)
        ),

    CONSTRAINT fk_case_links_fir1
        FOREIGN KEY (fir_id_1)
        REFERENCES firs(id)
        ON UPDATE CASCADE
        ON DELETE CASCADE,

    CONSTRAINT fk_case_links_fir2
        FOREIGN KEY (fir_id_2)
        REFERENCES firs(id)
        ON UPDATE CASCADE
        ON DELETE CASCADE,

    CONSTRAINT fk_case_links_reviewer
        FOREIGN KEY (reviewed_by)
        REFERENCES users(id)
        ON UPDATE CASCADE
        ON DELETE SET NULL,

    INDEX idx_case_links_status (review_status),
    INDEX idx_case_links_fir1 (fir_id_1),
    INDEX idx_case_links_fir2 (fir_id_2)

) ENGINE=InnoDB;



CREATE TABLE IF NOT EXISTS tasks (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    task_title VARCHAR(200) NOT NULL,
    task_description TEXT NULL,

    related_fir_id BIGINT UNSIGNED NULL,
    related_case_link_id BIGINT UNSIGNED NULL,

    assigned_station_id BIGINT UNSIGNED NOT NULL,
    assigned_to BIGINT UNSIGNED NULL,
    created_by BIGINT UNSIGNED NOT NULL,

    priority ENUM(
        'LOW',
        'MEDIUM',
        'HIGH',
        'URGENT'
    ) NOT NULL DEFAULT 'MEDIUM',

    status ENUM(
        'CREATED',
        'ASSIGNED',
        'IN_PROGRESS',
        'COMPLETED',
        'ON_HOLD',
        'CANCELLED'
    ) NOT NULL DEFAULT 'CREATED',

    due_date DATETIME NULL,
    completed_at DATETIME NULL,
    completion_remarks TEXT NULL,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT fk_tasks_fir
        FOREIGN KEY (related_fir_id)
        REFERENCES firs(id)
        ON UPDATE CASCADE
        ON DELETE SET NULL,

    CONSTRAINT fk_tasks_case_link
        FOREIGN KEY (related_case_link_id)
        REFERENCES case_links(id)
        ON UPDATE CASCADE
        ON DELETE SET NULL,

    CONSTRAINT fk_tasks_station
        FOREIGN KEY (assigned_station_id)
        REFERENCES stations(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,

    CONSTRAINT fk_tasks_assigned_user
        FOREIGN KEY (assigned_to)
        REFERENCES users(id)
        ON UPDATE CASCADE
        ON DELETE SET NULL,

    CONSTRAINT fk_tasks_created_by
        FOREIGN KEY (created_by)
        REFERENCES users(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,

    INDEX idx_tasks_assigned_user (assigned_to),
    INDEX idx_tasks_station (assigned_station_id),
    INDEX idx_tasks_status (status),
    INDEX idx_tasks_due_date (due_date)

) ENGINE=InnoDB;





--CHANGES--

USE `case-system`;

-- =========================================================
-- TABLE 1: UPDATE FIRS
-- =========================================================

ALTER TABLE firs
    ADD COLUMN incident_time TIME NULL AFTER incident_date,
    ADD COLUMN crime_category VARCHAR(100) NULL AFTER incident_type,
    ADD COLUMN law_regime ENUM('IPC', 'BNS') NULL AFTER crime_category,
    ADD COLUMN assigned_to BIGINT UNSIGNED NULL AFTER registered_by,
    ADD COLUMN assigned_by BIGINT UNSIGNED NULL AFTER assigned_to,
    ADD COLUMN assigned_at DATETIME NULL AFTER assigned_by;

ALTER TABLE firs
    ADD CONSTRAINT fk_firs_assigned_to
        FOREIGN KEY (assigned_to)
        REFERENCES users(id)
        ON UPDATE CASCADE
        ON DELETE SET NULL,
    ADD CONSTRAINT fk_firs_assigned_by
        FOREIGN KEY (assigned_by)
        REFERENCES users(id)
        ON UPDATE CASCADE
        ON DELETE SET NULL;

CREATE INDEX idx_firs_crime_category
    ON firs(crime_category);

CREATE INDEX idx_firs_assigned_to
    ON firs(assigned_to);

CREATE INDEX idx_firs_law_regime
    ON firs(law_regime);


-- =========================================================
-- TABLE 2: UPDATE FIR_PERSONS
-- Add ACCUSED role
-- =========================================================

ALTER TABLE fir_persons
    MODIFY COLUMN person_role ENUM(
        'COMPLAINANT',
        'VICTIM',
        'WITNESS',
        'SUSPECT',
        'ACCUSED',
        'OTHER'
    ) NOT NULL DEFAULT 'OTHER';


-- =========================================================
-- TABLE 3: LEGAL_PROVISIONS
-- Master list of legal acts and sections
-- =========================================================

CREATE TABLE IF NOT EXISTS legal_provisions (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    act_name VARCHAR(150) NOT NULL,

    section_number VARCHAR(30) NOT NULL,

    section_title VARCHAR(255) NOT NULL,

    meaning TEXT NOT NULL,

    punishment TEXT NULL,

    effective_from DATE NOT NULL,

    effective_until DATE NULL,

    is_active BOOLEAN NOT NULL DEFAULT TRUE,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT uq_legal_provision
        UNIQUE (act_name, section_number, effective_from),

    INDEX idx_legal_act (act_name),

    INDEX idx_legal_section (section_number),

    INDEX idx_legal_active (is_active),

    INDEX idx_legal_effective_dates (
        effective_from,
        effective_until
    )
) ENGINE=InnoDB;


-- =========================================================
-- TABLE 4: FIR_LEGAL_SECTIONS
-- Legal provisions linked to individual FIRs
-- =========================================================

CREATE TABLE IF NOT EXISTS fir_legal_sections (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    fir_id BIGINT UNSIGNED NOT NULL,

    legal_provision_id BIGINT UNSIGNED NOT NULL,

    suggestion_source ENUM(
        'RULE_BASED',
        'AI_ML',
        'MANUAL'
    ) NOT NULL DEFAULT 'MANUAL',

    review_status ENUM(
        'PROPOSED',
        'ACCEPTED',
        'REJECTED'
    ) NOT NULL DEFAULT 'PROPOSED',

    is_applied BOOLEAN NOT NULL DEFAULT FALSE,

    reviewed_by BIGINT UNSIGNED NULL,

    reviewed_at DATETIME NULL,

    remarks TEXT NULL,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_fir_legal_provision
        UNIQUE (fir_id, legal_provision_id),

    CONSTRAINT fk_fir_legal_fir
        FOREIGN KEY (fir_id)
        REFERENCES firs(id)
        ON UPDATE CASCADE
        ON DELETE CASCADE,

    CONSTRAINT fk_fir_legal_provision
        FOREIGN KEY (legal_provision_id)
        REFERENCES legal_provisions(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,

    CONSTRAINT fk_fir_legal_reviewer
        FOREIGN KEY (reviewed_by)
        REFERENCES users(id)
        ON UPDATE CASCADE
        ON DELETE SET NULL,

    INDEX idx_fir_legal_fir (fir_id),

    INDEX idx_fir_legal_provision (legal_provision_id),

    INDEX idx_fir_legal_review (review_status)

) ENGINE=InnoDB;


-- =========================================================
-- TABLE 5: VERIFY UPDATED DATABASE
-- =========================================================

SHOW TABLES;

SHOW CREATE TABLE firs;

SHOW CREATE TABLE fir_persons;

SHOW CREATE TABLE legal_provisions;

SHOW CREATE TABLE fir_legal_sections;


CREATE TABLE IF NOT EXISTS case_link_reviews (

    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,

    case_link_id BIGINT UNSIGNED NOT NULL,

    previous_status VARCHAR(32) NULL,

    new_status VARCHAR(32) NOT NULL,

    review_remarks TEXT NULL,

    reviewed_by BIGINT UNSIGNED NULL,

    reviewed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (id),

    INDEX ix_case_link_reviews_case_link_id (case_link_id),

    INDEX ix_case_link_reviews_reviewed_by (reviewed_by),

    CONSTRAINT fk_case_link_reviews_case_link
        FOREIGN KEY (case_link_id)
        REFERENCES case_links(id)
        ON DELETE CASCADE,

    CONSTRAINT fk_case_link_reviews_user
        FOREIGN KEY (reviewed_by)
        REFERENCES users(id)
        ON DELETE SET NULL

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;





-- =========================================================
-- COURT TRACKING MODULE
-- Database: Existing Police Case System Database
-- =========================================================

-- 1. COURT CASES
CREATE TABLE IF NOT EXISTS court_cases (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,

    case_number VARCHAR(100) NOT NULL,
    case_title VARCHAR(255) NOT NULL,

    court_name VARCHAR(200) NOT NULL,
    court_type ENUM(
        'DISTRICT_COURT',
        'SESSIONS_COURT',
        'HIGH_COURT',
        'SUPREME_COURT',
        'MAGISTRATE_COURT',
        'SPECIAL_COURT',
        'OTHER'
    ) NOT NULL DEFAULT 'OTHER',

    court_district VARCHAR(100) NULL,
    court_state VARCHAR(100) NOT NULL DEFAULT 'Maharashtra',
    courtroom_number VARCHAR(50) NULL,

    judge_name VARCHAR(150) NULL,
    prosecutor_name VARCHAR(150) NULL,

    filing_date DATE NULL,
    judgment_date DATE NULL,

    case_status ENUM(
        'PENDING_FILING',
        'FILED',
        'UNDER_TRIAL',
        'DISPOSED',
        'TRANSFERRED',
        'WITHDRAWN',
        'CLOSED'
    ) NOT NULL DEFAULT 'PENDING_FILING',

    final_outcome ENUM(
        'NOT_DECIDED',
        'CONVICTED',
        'ACQUITTED',
        'PARTLY_CONVICTED',
        'DISMISSED',
        'WITHDRAWN',
        'TRANSFERRED',
        'OTHER'
    ) NOT NULL DEFAULT 'NOT_DECIDED',

    remarks TEXT NULL,

    station_id BIGINT UNSIGNED NOT NULL,
    created_by BIGINT UNSIGNED NOT NULL,
    updated_by BIGINT UNSIGNED NULL,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    PRIMARY KEY (id),

    UNIQUE KEY uq_court_case_number_court (
        case_number,
        court_name
    ),

    KEY idx_court_cases_station (station_id),
    KEY idx_court_cases_status (case_status),
    KEY idx_court_cases_filing_date (filing_date),
    KEY idx_court_cases_judgment_date (judgment_date),

    CONSTRAINT fk_court_cases_station
        FOREIGN KEY (station_id)
        REFERENCES stations(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,

    CONSTRAINT fk_court_cases_created_by
        FOREIGN KEY (created_by)
        REFERENCES users(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,

    CONSTRAINT fk_court_cases_updated_by
        FOREIGN KEY (updated_by)
        REFERENCES users(id)
        ON UPDATE CASCADE
        ON DELETE SET NULL

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


-- 2. COURT CASE ↔ FIR MAPPING
CREATE TABLE IF NOT EXISTS court_case_firs (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,

    court_case_id BIGINT UNSIGNED NOT NULL,
    fir_id BIGINT UNSIGNED NOT NULL,

    added_by BIGINT UNSIGNED NOT NULL,
    added_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (id),

    UNIQUE KEY uq_court_case_fir (
        court_case_id,
        fir_id
    ),

    KEY idx_ccf_fir (fir_id),

    CONSTRAINT fk_ccf_court_case
        FOREIGN KEY (court_case_id)
        REFERENCES court_cases(id)
        ON UPDATE CASCADE
        ON DELETE CASCADE,

    CONSTRAINT fk_ccf_fir
        FOREIGN KEY (fir_id)
        REFERENCES firs(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,

    CONSTRAINT fk_ccf_added_by
        FOREIGN KEY (added_by)
        REFERENCES users(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


-- 3. COURT HEARINGS
CREATE TABLE IF NOT EXISTS court_hearings (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,

    court_case_id BIGINT UNSIGNED NOT NULL,

    hearing_number INT UNSIGNED NOT NULL,
    hearing_date DATE NOT NULL,
    hearing_time TIME NULL,

    courtroom_number VARCHAR(50) NULL,
    hearing_purpose VARCHAR(255) NOT NULL,

    hearing_status ENUM(
        'SCHEDULED',
        'COMPLETED',
        'POSTPONED',
        'CANCELLED'
    ) NOT NULL DEFAULT 'SCHEDULED',

    hearing_outcome TEXT NULL,
    next_hearing_date DATE NULL,

    presiding_judge VARCHAR(150) NULL,
    remarks TEXT NULL,

    created_by BIGINT UNSIGNED NOT NULL,
    updated_by BIGINT UNSIGNED NULL,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    PRIMARY KEY (id),

    UNIQUE KEY uq_court_hearing_number (
        court_case_id,
        hearing_number
    ),

    KEY idx_hearings_date (hearing_date),
    KEY idx_hearings_status (hearing_status),
    KEY idx_hearings_case (court_case_id),

    CONSTRAINT fk_hearings_court_case
        FOREIGN KEY (court_case_id)
        REFERENCES court_cases(id)
        ON UPDATE CASCADE
        ON DELETE CASCADE,

    CONSTRAINT fk_hearings_created_by
        FOREIGN KEY (created_by)
        REFERENCES users(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,

    CONSTRAINT fk_hearings_updated_by
        FOREIGN KEY (updated_by)
        REFERENCES users(id)
        ON UPDATE CASCADE
        ON DELETE SET NULL

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


-- 4. COURT DOCUMENTS
CREATE TABLE IF NOT EXISTS court_documents (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,

    court_case_id BIGINT UNSIGNED NOT NULL,
    hearing_id BIGINT UNSIGNED NULL,

    document_title VARCHAR(200) NOT NULL,

    document_type ENUM(
        'COURT_ORDER',
        'SUMMONS',
        'WARRANT',
        'CHARGE_SHEET',
        'JUDGMENT',
        'BAIL_ORDER',
        'NOTICE',
        'APPLICATION',
        'OTHER'
    ) NOT NULL DEFAULT 'OTHER',

    original_filename VARCHAR(255) NOT NULL,
    stored_filename VARCHAR(255) NOT NULL,
    storage_path VARCHAR(500) NOT NULL,

    mime_type VARCHAR(150) NULL,
    file_size BIGINT UNSIGNED NULL,
    sha256_hash CHAR(64) NULL,

    document_date DATE NULL,
    description TEXT NULL,

    uploaded_by BIGINT UNSIGNED NOT NULL,
    uploaded_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (id),

    KEY idx_court_documents_case (court_case_id),
    KEY idx_court_documents_hearing (hearing_id),
    KEY idx_court_documents_type (document_type),

    CONSTRAINT fk_court_documents_case
        FOREIGN KEY (court_case_id)
        REFERENCES court_cases(id)
        ON UPDATE CASCADE
        ON DELETE CASCADE,

    CONSTRAINT fk_court_documents_hearing
        FOREIGN KEY (hearing_id)
        REFERENCES court_hearings(id)
        ON UPDATE CASCADE
        ON DELETE SET NULL,

    CONSTRAINT fk_court_documents_uploader
        FOREIGN KEY (uploaded_by)
        REFERENCES users(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


-- 5. COURT ATTENDANCE
CREATE TABLE IF NOT EXISTS court_attendance (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,

    court_case_id BIGINT UNSIGNED NOT NULL,
    hearing_id BIGINT UNSIGNED NOT NULL,

    participant_type ENUM(
        'OFFICER',
        'WITNESS',
        'PROSECUTOR',
        'OTHER'
    ) NOT NULL,

    user_id BIGINT UNSIGNED NULL,
    participant_name VARCHAR(150) NOT NULL,

    attendance_status ENUM(
        'PRESENT',
        'ABSENT',
        'EXCUSED',
        'NOT_RECORDED'
    ) NOT NULL DEFAULT 'NOT_RECORDED',

    summons_status ENUM(
        'NOT_REQUIRED',
        'ISSUED',
        'SERVED',
        'NOT_SERVED',
        'UNKNOWN'
    ) NOT NULL DEFAULT 'UNKNOWN',

    remarks TEXT NULL,

    recorded_by BIGINT UNSIGNED NOT NULL,
    recorded_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (id),

    UNIQUE KEY uq_hearing_participant (
        hearing_id,
        participant_type,
        participant_name
    ),

    KEY idx_attendance_case (court_case_id),
    KEY idx_attendance_user (user_id),

    CONSTRAINT fk_attendance_case
        FOREIGN KEY (court_case_id)
        REFERENCES court_cases(id)
        ON UPDATE CASCADE
        ON DELETE CASCADE,

    CONSTRAINT fk_attendance_hearing
        FOREIGN KEY (hearing_id)
        REFERENCES court_hearings(id)
        ON UPDATE CASCADE
        ON DELETE CASCADE,

    CONSTRAINT fk_attendance_user
        FOREIGN KEY (user_id)
        REFERENCES users(id)
        ON UPDATE CASCADE
        ON DELETE SET NULL,

    CONSTRAINT fk_attendance_recorded_by
        FOREIGN KEY (recorded_by)
        REFERENCES users(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


-- 6. COURT CASE HISTORY
CREATE TABLE IF NOT EXISTS court_case_history (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,

    court_case_id BIGINT UNSIGNED NOT NULL,

    action_type VARCHAR(100) NOT NULL,
    description TEXT NOT NULL,

    previous_values JSON NULL,
    new_values JSON NULL,

    performed_by BIGINT UNSIGNED NULL,
    performed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (id),

    KEY idx_court_history_case (court_case_id),
    KEY idx_court_history_actor (performed_by),
    KEY idx_court_history_date (performed_at),

    CONSTRAINT fk_court_history_case
        FOREIGN KEY (court_case_id)
        REFERENCES court_cases(id)
        ON UPDATE CASCADE
        ON DELETE CASCADE,

    CONSTRAINT fk_court_history_user
        FOREIGN KEY (performed_by)
        REFERENCES users(id)
        ON UPDATE CASCADE
        ON DELETE SET NULL

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


USE `case-system`;

-- =========================================================
-- TASK TABLE COMPATIBILITY MIGRATION
-- Aligns MySQL tasks table with the existing Task model
-- and task_service.py.
-- =========================================================

-- 1. task_description is optional in TaskCreate and Task model.
ALTER TABLE tasks
    MODIFY COLUMN task_description TEXT NULL;

-- 2. assigned_to is optional when a task is created.
-- Drop the old FK first so its ON DELETE rule can be changed.
ALTER TABLE tasks
    DROP FOREIGN KEY fk_tasks_assigned_user;

-- 3. Allow tasks to remain unassigned.
-- If an investigator account is deleted, keep the task and
-- set assigned_to to NULL.
ALTER TABLE tasks
    MODIFY COLUMN assigned_to BIGINT UNSIGNED NULL;

ALTER TABLE tasks
    ADD CONSTRAINT fk_tasks_assigned_user
        FOREIGN KEY (assigned_to)
        REFERENCES users(id)
        ON UPDATE CASCADE
        ON DELETE SET NULL;

-- 4. Verify the updated columns.
SHOW COLUMNS FROM tasks
WHERE Field IN ('task_description', 'assigned_to');

-- 5. Verify the assigned user foreign key.
SELECT
    CONSTRAINT_NAME,
    COLUMN_NAME,
    REFERENCED_TABLE_NAME,
    REFERENCED_COLUMN_NAME
FROM information_schema.KEY_COLUMN_USAGE
WHERE TABLE_SCHEMA = DATABASE()
  AND TABLE_NAME = 'tasks'
  AND COLUMN_NAME = 'assigned_to'
  AND REFERENCED_TABLE_NAME IS NOT NULL;


ALTER TABLE users
ADD COLUMN profile_image_path VARCHAR(255) NULL
AFTER phone_number;

USE `case-system`;

CREATE TABLE `notifications` (
  `id` bigint unsigned NOT NULL AUTO_INCREMENT,
  `recipient_user_id` bigint unsigned NOT NULL,
  `station_id` bigint unsigned DEFAULT NULL,
  `created_by` bigint unsigned DEFAULT NULL,
  `notification_type` varchar(60) COLLATE utf8mb4_unicode_ci NOT NULL,
  `title` varchar(180) COLLATE utf8mb4_unicode_ci NOT NULL,
  `message` text COLLATE utf8mb4_unicode_ci NOT NULL,
  `related_entity_type` varchar(80) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `related_entity_id` bigint unsigned DEFAULT NULL,
  `priority` enum('LOW','NORMAL','HIGH','URGENT') COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'NORMAL',
  `is_read` tinyint(1) NOT NULL DEFAULT '0',
  `read_at` datetime DEFAULT NULL,
  `created_at` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `deleted_by_sender_at` datetime DEFAULT NULL,
  `deleted_by_recipient_at` datetime DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_notifications_recipient_created` (`recipient_user_id`,`created_at`),
  KEY `idx_notifications_recipient_read` (`recipient_user_id`,`is_read`),
  KEY `idx_notifications_station` (`station_id`),
  KEY `idx_notifications_type` (`notification_type`),
  KEY `fk_notifications_creator` (`created_by`),
  CONSTRAINT `fk_notifications_creator`
    FOREIGN KEY (`created_by`) REFERENCES `users` (`id`)
    ON DELETE SET NULL ON UPDATE CASCADE,
  CONSTRAINT `fk_notifications_recipient`
    FOREIGN KEY (`recipient_user_id`) REFERENCES `users` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `fk_notifications_station`
    FOREIGN KEY (`station_id`) REFERENCES `stations` (`id`)
    ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB
  AUTO_INCREMENT=11
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_unicode_ci;

DESC notifications;

USE `case-system`;

-- =====================================================
-- NOTIFICATION ATTACHMENTS
-- One notification can contain multiple attachments.
-- =====================================================

CREATE TABLE IF NOT EXISTS notification_attachments (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,

    notification_id BIGINT UNSIGNED NOT NULL,

    original_filename VARCHAR(255) NOT NULL,
    stored_filename VARCHAR(255) NOT NULL,
    file_path VARCHAR(500) NOT NULL,

    mime_type VARCHAR(150) NULL,
    file_size BIGINT UNSIGNED NOT NULL,

    uploaded_by BIGINT UNSIGNED NOT NULL,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_notification_attachments_notification
        FOREIGN KEY (notification_id)
        REFERENCES notifications(id)
        ON UPDATE CASCADE
        ON DELETE CASCADE,

    CONSTRAINT fk_notification_attachments_user
        FOREIGN KEY (uploaded_by)
        REFERENCES users(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,

    INDEX idx_notification_attachment_notification (
        notification_id
    ),

    INDEX idx_notification_attachment_uploaded_by (
        uploaded_by
    )
) ENGINE=InnoDB;


-- =====================================================
-- VERIFICATION
-- =====================================================

SHOW COLUMNS FROM notifications;
SHOW TABLES LIKE 'notification_attachments';



USE `case-system`;

CREATE TABLE IF NOT EXISTS notification_replies (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    notification_id BIGINT UNSIGNED NOT NULL,
    sender_user_id BIGINT UNSIGNED NOT NULL,
    message TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_notification_replies_notification
        FOREIGN KEY (notification_id)
        REFERENCES notifications(id)
        ON UPDATE CASCADE ON DELETE CASCADE,

    CONSTRAINT fk_notification_replies_sender
        FOREIGN KEY (sender_user_id)
        REFERENCES users(id)
        ON UPDATE CASCADE ON DELETE RESTRICT,

    INDEX idx_notification_replies_notification (notification_id),
    INDEX idx_notification_replies_sender (sender_user_id)
) ENGINE=InnoDB;


CREATE TABLE IF NOT EXISTS notification_reply_reads (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    reply_id BIGINT UNSIGNED NOT NULL,
    user_id BIGINT UNSIGNED NOT NULL,
    read_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_notification_reply_reads_reply
        FOREIGN KEY (reply_id)
        REFERENCES notification_replies(id)
        ON UPDATE CASCADE ON DELETE CASCADE,

    CONSTRAINT fk_notification_reply_reads_user
        FOREIGN KEY (user_id)
        REFERENCES users(id)
        ON UPDATE CASCADE ON DELETE CASCADE,

    UNIQUE KEY uq_notification_reply_user (reply_id, user_id),
    INDEX idx_notification_reply_reads_user (user_id)
) ENGINE=InnoDB;


SHOW TABLES LIKE 'notification%';
-- =========================================================
-- INVESTIGATION CHAIN BUILDER + INVESTIGATION TIMELINE
-- =========================================================

CREATE TABLE IF NOT EXISTS investigation_chain_links (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    fir_id BIGINT UNSIGNED NOT NULL,

    source_type ENUM(
        'FIR', 'PERSON', 'VEHICLE', 'EVIDENCE', 'LOCATION'
    ) NOT NULL,
    source_id BIGINT UNSIGNED NOT NULL,
    source_label VARCHAR(255) NOT NULL,

    target_type ENUM(
        'FIR', 'PERSON', 'VEHICLE', 'EVIDENCE', 'LOCATION'
    ) NOT NULL,
    target_id BIGINT UNSIGNED NOT NULL,
    target_label VARCHAR(255) NOT NULL,

    relation_type VARCHAR(100) NOT NULL,
    description TEXT NULL,

    review_status ENUM(
        'PENDING', 'VERIFIED', 'REJECTED'
    ) NOT NULL DEFAULT 'PENDING',

    created_by BIGINT UNSIGNED NULL,
    reviewed_by BIGINT UNSIGNED NULL,
    reviewed_at DATETIME NULL,
    review_remarks TEXT NULL,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    PRIMARY KEY (id),
    INDEX idx_chain_fir (fir_id),
    INDEX idx_chain_source (source_type, source_id),
    INDEX idx_chain_target (target_type, target_id),

    CONSTRAINT fk_chain_fir
        FOREIGN KEY (fir_id) REFERENCES firs(id)
        ON DELETE CASCADE ON UPDATE CASCADE,

    CONSTRAINT fk_chain_creator
        FOREIGN KEY (created_by) REFERENCES users(id)
        ON DELETE SET NULL ON UPDATE CASCADE,

    CONSTRAINT fk_chain_reviewer
        FOREIGN KEY (reviewed_by) REFERENCES users(id)
        ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


CREATE TABLE IF NOT EXISTS investigation_events (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    fir_id BIGINT UNSIGNED NOT NULL,

    event_type VARCHAR(80) NOT NULL,
    title VARCHAR(200) NOT NULL,
    description TEXT NULL,
    event_date DATETIME NOT NULL,

    created_by BIGINT UNSIGNED NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (id),
    INDEX idx_investigation_event_fir_date (fir_id, event_date),

    CONSTRAINT fk_investigation_event_fir
        FOREIGN KEY (fir_id) REFERENCES firs(id)
        ON DELETE CASCADE ON UPDATE CASCADE,

    CONSTRAINT fk_investigation_event_creator
        FOREIGN KEY (created_by) REFERENCES users(id)
        ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;







































CREATE TABLE IF NOT EXISTS coordination_requests (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,

    request_type ENUM(
        'REFERRAL',
        'TRANSFER',
        'EVIDENCE'
    ) NOT NULL,

    fir_id BIGINT UNSIGNED NOT NULL,
    evidence_id BIGINT UNSIGNED NULL,

    from_station_id BIGINT UNSIGNED NOT NULL,
    to_station_id BIGINT UNSIGNED NOT NULL,

    requested_by BIGINT UNSIGNED NOT NULL,
    reviewed_by BIGINT UNSIGNED NULL,

    request_message TEXT NULL,
    decision_message TEXT NULL,

    status ENUM(
        'PENDING',
        'APPROVED',
        'REJECTED',
        'COMPLETED',
        'CANCELLED'
    ) NOT NULL DEFAULT 'PENDING',

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reviewed_at DATETIME NULL,

    PRIMARY KEY (id),

    CONSTRAINT fk_coord_fir
        FOREIGN KEY (fir_id)
        REFERENCES firs(id)
        ON UPDATE CASCADE
        ON DELETE CASCADE,

    CONSTRAINT fk_coord_evidence
        FOREIGN KEY (evidence_id)
        REFERENCES evidence(id)
        ON UPDATE CASCADE
        ON DELETE SET NULL,

    CONSTRAINT fk_coord_from_station
        FOREIGN KEY (from_station_id)
        REFERENCES stations(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,

    CONSTRAINT fk_coord_to_station
        FOREIGN KEY (to_station_id)
        REFERENCES stations(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,

    CONSTRAINT fk_coord_requested_by
        FOREIGN KEY (requested_by)
        REFERENCES users(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,

    CONSTRAINT fk_coord_reviewed_by
        FOREIGN KEY (reviewed_by)
        REFERENCES users(id)
        ON UPDATE CASCADE
        ON DELETE SET NULL,

    INDEX idx_coord_status (status),
    INDEX idx_coord_fir (fir_id),
    INDEX idx_coord_evidence (evidence_id),
    INDEX idx_coord_from_station (from_station_id),
    INDEX idx_coord_to_station (to_station_id),
    INDEX idx_coord_created (created_at)

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


CREATE TABLE IF NOT EXISTS coordination_audit_logs (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,

    request_id BIGINT UNSIGNED NOT NULL,
    action VARCHAR(60) NOT NULL,
    performed_by BIGINT UNSIGNED NOT NULL,
    details TEXT NULL,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (id),

    CONSTRAINT fk_coord_audit_request
        FOREIGN KEY (request_id)
        REFERENCES coordination_requests(id)
        ON UPDATE CASCADE
        ON DELETE CASCADE,

    CONSTRAINT fk_coord_audit_user
        FOREIGN KEY (performed_by)
        REFERENCES users(id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,

    INDEX idx_coord_audit_request (request_id),
    INDEX idx_coord_audit_user (performed_by),
    INDEX idx_coord_audit_created (created_at)

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;




















USE `case-system`;


ALTER TABLE `users`
ADD COLUMN `profile_photo` VARCHAR(255) NULL
AFTER `updated_at`;


ALTER TABLE `notification_attachments`
ADD COLUMN `reply_id` BIGINT UNSIGNED NULL
AFTER `notification_id`;

CREATE INDEX `idx_notification_attachment_reply`
ON `notification_attachments` (`reply_id`);

ALTER TABLE `notification_attachments`
ADD CONSTRAINT `fk_notification_attachment_reply`
FOREIGN KEY (`reply_id`)
REFERENCES `notification_replies` (`id`)
ON DELETE CASCADE
ON UPDATE CASCADE;






KEY `fk_firs_assigned_by` (`assigned_by`),
KEY `idx_firs_crime_category` (`crime_category`),
KEY `idx_firs_assigned_to` (`assigned_to`),

CONSTRAINT `fk_firs_assigned_by`
    FOREIGN KEY (`assigned_by`)
    REFERENCES `users` (`id`)
    ON DELETE SET NULL ON UPDATE CASCADE,

CONSTRAINT `fk_firs_assigned_to`
    FOREIGN KEY (`assigned_to`)
    REFERENCES `users` (`id`)
    ON DELETE SET NULL ON UPDATE CASCADE
    
    
    
    
    
    
    USE `case-system`;

-- 1. Total tables
SELECT COUNT(*) AS total_tables
FROM information_schema.tables
WHERE table_schema = 'case-system'
AND table_type = 'BASE TABLE';

-- 2. Check missing tables
SHOW TABLES;

-- 3. Check important columns
SHOW COLUMNS FROM `users`;
SHOW COLUMNS FROM `firs`;
SHOW COLUMNS FROM `notification_attachments`;

-- 4. Check important foreign keys
SHOW CREATE TABLE `fir_documents`;
SHOW CREATE TABLE `notification_attachments`;
SHOW CREATE TABLE `firs`;

-- 5. Check foreign key count
SELECT COUNT(*) AS total_foreign_keys
FROM information_schema.referential_constraints
WHERE constraint_schema = 'case-system';