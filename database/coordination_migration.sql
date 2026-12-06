USE `case-system`;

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