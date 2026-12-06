-- ============================================================
-- RESOURCE ALLOCATION + MONTE CARLO MIGRATION
-- Database: case-system
-- MySQL / InnoDB
-- Run ONCE after taking a database backup.
-- ============================================================

USE `case-system`;

-- ============================================================
-- 1. EXTEND EXISTING TASKS TABLE
-- ============================================================

ALTER TABLE tasks
    ADD COLUMN task_category VARCHAR(60)
        NOT NULL DEFAULT 'GENERAL',

    ADD COLUMN generation_source ENUM('AUTO', 'MANUAL')
        NOT NULL DEFAULT 'MANUAL',

    ADD COLUMN generation_key VARCHAR(191) NULL,

    ADD COLUMN generation_status ENUM(
        'PENDING_REVIEW',
        'APPROVED',
        'REJECTED'
    ) NULL,

    ADD COLUMN required_skill VARCHAR(100) NULL,

    ADD COLUMN min_duration_days DECIMAL(8,2) NULL,

    ADD COLUMN estimated_duration_days DECIMAL(8,2) NULL,

    ADD COLUMN max_duration_days DECIMAL(8,2) NULL,

    ADD COLUMN priority_score DECIMAL(6,2)
        NOT NULL DEFAULT 0.00,

    ADD UNIQUE KEY uq_tasks_generation_key (generation_key),

    ADD KEY idx_tasks_category (task_category),

    ADD KEY idx_tasks_generation_source (generation_source),

    ADD KEY idx_tasks_generation_status (generation_status),

    ADD KEY idx_tasks_priority_score (priority_score);


-- ============================================================
-- 2. INVESTIGATOR RESOURCE PROFILES
-- ============================================================

CREATE TABLE investigator_resource_profiles (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,

    user_id BIGINT UNSIGNED NOT NULL,

    skills JSON NULL,

    max_active_tasks INT UNSIGNED NOT NULL DEFAULT 10,

    availability_probability DECIMAL(5,4)
        NOT NULL DEFAULT 1.0000,

    is_active TINYINT(1) NOT NULL DEFAULT 1,

    updated_by BIGINT UNSIGNED NULL,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    PRIMARY KEY (id),

    UNIQUE KEY uq_resource_profile_user (user_id),

    KEY idx_resource_profile_active (is_active),

    CONSTRAINT fk_resource_profile_user
        FOREIGN KEY (user_id)
        REFERENCES users(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE,

    CONSTRAINT fk_resource_profile_updated_by
        FOREIGN KEY (updated_by)
        REFERENCES users(id)
        ON DELETE SET NULL
        ON UPDATE CASCADE

) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- 3. OPTIMIZATION / ALLOCATION RUNS
-- ============================================================

CREATE TABLE allocation_runs (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,

    station_id BIGINT UNSIGNED NULL,

    created_by BIGINT UNSIGNED NOT NULL,

    strategy VARCHAR(40) NOT NULL DEFAULT 'BALANCED',

    run_status ENUM(
        'COMPLETED',
        'FAILED',
        'CANCELLED'
    ) NOT NULL DEFAULT 'COMPLETED',

    configuration JSON NULL,

    result_summary JSON NULL,

    total_tasks INT UNSIGNED NOT NULL DEFAULT 0,

    recommended_tasks INT UNSIGNED NOT NULL DEFAULT 0,

    unallocated_tasks INT UNSIGNED NOT NULL DEFAULT 0,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (id),

    KEY idx_allocation_runs_station (station_id),

    KEY idx_allocation_runs_creator (created_by),

    KEY idx_allocation_runs_created (created_at),

    CONSTRAINT fk_allocation_runs_station
        FOREIGN KEY (station_id)
        REFERENCES stations(id)
        ON DELETE SET NULL
        ON UPDATE CASCADE,

    CONSTRAINT fk_allocation_runs_creator
        FOREIGN KEY (created_by)
        REFERENCES users(id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE

) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- 4. ALLOCATION RECOMMENDATIONS
-- Recommendations do NOT automatically assign tasks.
-- ============================================================

CREATE TABLE allocation_recommendations (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,

    allocation_run_id BIGINT UNSIGNED NOT NULL,

    task_id BIGINT UNSIGNED NOT NULL,

    recommended_investigator_id BIGINT UNSIGNED NULL,

    compatibility_score DECIMAL(7,4)
        NOT NULL DEFAULT 0.0000,

    recommendation_reason TEXT NULL,

    decision_status ENUM(
        'PENDING',
        'APPROVED',
        'REJECTED'
    ) NOT NULL DEFAULT 'PENDING',

    decided_by BIGINT UNSIGNED NULL,

    decided_at DATETIME NULL,

    decision_remarks TEXT NULL,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (id),

    UNIQUE KEY uq_allocation_run_task (
        allocation_run_id,
        task_id
    ),

    KEY idx_recommendation_task (task_id),

    KEY idx_recommendation_investigator (
        recommended_investigator_id
    ),

    KEY idx_recommendation_status (decision_status),

    CONSTRAINT fk_recommendation_run
        FOREIGN KEY (allocation_run_id)
        REFERENCES allocation_runs(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE,

    CONSTRAINT fk_recommendation_task
        FOREIGN KEY (task_id)
        REFERENCES tasks(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE,

    CONSTRAINT fk_recommendation_investigator
        FOREIGN KEY (recommended_investigator_id)
        REFERENCES users(id)
        ON DELETE SET NULL
        ON UPDATE CASCADE,

    CONSTRAINT fk_recommendation_decided_by
        FOREIGN KEY (decided_by)
        REFERENCES users(id)
        ON DELETE SET NULL
        ON UPDATE CASCADE

) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- 5. MONTE CARLO SIMULATION RUNS
-- ============================================================

CREATE TABLE monte_carlo_runs (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,

    allocation_run_id BIGINT UNSIGNED NOT NULL,

    created_by BIGINT UNSIGNED NOT NULL,

    iterations INT UNSIGNED NOT NULL DEFAULT 5000,

    random_seed BIGINT NULL,

    simulation_config JSON NULL,

    result_summary JSON NULL,

    simulation_status ENUM(
        'COMPLETED',
        'FAILED'
    ) NOT NULL DEFAULT 'COMPLETED',

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (id),

    KEY idx_monte_carlo_allocation (allocation_run_id),

    KEY idx_monte_carlo_creator (created_by),

    KEY idx_monte_carlo_created (created_at),

    CONSTRAINT fk_monte_carlo_allocation
        FOREIGN KEY (allocation_run_id)
        REFERENCES allocation_runs(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE,

    CONSTRAINT fk_monte_carlo_creator
        FOREIGN KEY (created_by)
        REFERENCES users(id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE

) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_unicode_ci;


-- ============================================================
-- MIGRATION COMPLETE
-- ============================================================


CREATE TABLE IF NOT EXISTS task_submissions (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    task_id BIGINT UNSIGNED NOT NULL,
    submitted_by BIGINT UNSIGNED NOT NULL,
    completion_remarks TEXT NOT NULL,
    records_details TEXT NULL,
    submitted_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (id),
    INDEX ix_task_submissions_task_id (task_id),

    CONSTRAINT fk_task_submissions_task
        FOREIGN KEY (task_id)
        REFERENCES tasks(id)
        ON DELETE CASCADE,

    CONSTRAINT fk_task_submissions_user
        FOREIGN KEY (submitted_by)
        REFERENCES users(id)
        ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


CREATE TABLE IF NOT EXISTS task_attachments (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    submission_id BIGINT UNSIGNED NOT NULL,
    task_id BIGINT UNSIGNED NOT NULL,
    uploaded_by BIGINT UNSIGNED NOT NULL,
    original_filename VARCHAR(255) NOT NULL,
    stored_filename VARCHAR(255) NOT NULL,
    mime_type VARCHAR(120) NOT NULL,
    file_size BIGINT UNSIGNED NOT NULL,
    uploaded_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (id),
    UNIQUE KEY uq_task_attachments_stored_filename (stored_filename),
    INDEX ix_task_attachments_submission_id (submission_id),
    INDEX ix_task_attachments_task_id (task_id),

    CONSTRAINT fk_task_attachments_submission
        FOREIGN KEY (submission_id)
        REFERENCES task_submissions(id)
        ON DELETE CASCADE,

    CONSTRAINT fk_task_attachments_task
        FOREIGN KEY (task_id)
        REFERENCES tasks(id)
        ON DELETE CASCADE,

    CONSTRAINT fk_task_attachments_user
        FOREIGN KEY (uploaded_by)
        REFERENCES users(id)
        ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;