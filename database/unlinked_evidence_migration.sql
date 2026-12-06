
-- ============================================================
-- PROJECT: POLICE CASE LINKING SYSTEM
-- MIGRATION: UNLINKED EVIDENCE DISCOVERY
-- DATABASE: police_case_system
-- MYSQL VERSION: 8.0+
--
-- Existing columns and foreign keys are preserved.
-- Safe to execute more than once.
-- ============================================================


-- 1. SELECT DATABASE



-- 2. CHECK THAT EVIDENCE TABLE EXISTS

SELECT
    TABLE_NAME
FROM information_schema.TABLES
WHERE TABLE_SCHEMA = DATABASE()
  AND TABLE_NAME = 'evidence';


-- 3. MAKE FIR_ID NULLABLE
--
-- This allows evidence to be uploaded without
-- assigning it to an FIR initially.
--
-- Existing foreign key fk_evidence_fir is preserved.

ALTER TABLE evidence
MODIFY COLUMN fir_id BIGINT UNSIGNED NULL;


-- 4. ADD LINK_STATUS COLUMN IF IT DOES NOT EXIST

SET @column_exists = (
    SELECT COUNT(*)
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'evidence'
      AND COLUMN_NAME = 'link_status'
);

SET @sql = IF(
    @column_exists = 0,

    'ALTER TABLE evidence
     ADD COLUMN link_status
     ENUM(
         ''UNLINKED'',
         ''SUGGESTED'',
         ''VERIFIED'',
         ''REJECTED''
     )
     NOT NULL DEFAULT ''VERIFIED''
     AFTER custodian_station_id',

    'SELECT ''link_status column already exists. Skipping.'' AS migration_status'
);

PREPARE migration_statement FROM @sql;
EXECUTE migration_statement;
DEALLOCATE PREPARE migration_statement;


-- 5. ADD INDEX IF IT DOES NOT EXIST

SET @index_exists = (
    SELECT COUNT(*)
    FROM information_schema.STATISTICS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'evidence'
      AND INDEX_NAME = 'idx_evidence_link_status'
);

SET @sql = IF(
    @index_exists = 0,

    'CREATE INDEX idx_evidence_link_status
     ON evidence(link_status)',

    'SELECT ''link_status index already exists. Skipping.'' AS migration_status'
);

PREPARE migration_statement FROM @sql;
EXECUTE migration_statement;
DEALLOCATE PREPARE migration_statement;


-- 6. VERIFY FINAL TABLE STRUCTURE

SHOW COLUMNS FROM evidence;


-- 7. VERIFY FOREIGN KEYS
--
-- These existing foreign keys must remain intact.

SELECT
    CONSTRAINT_NAME,
    COLUMN_NAME,
    REFERENCED_TABLE_NAME,
    REFERENCED_COLUMN_NAME
FROM information_schema.KEY_COLUMN_USAGE
WHERE TABLE_SCHEMA = DATABASE()
  AND TABLE_NAME = 'evidence'
  AND REFERENCED_TABLE_NAME IS NOT NULL
ORDER BY CONSTRAINT_NAME;


-- 8. VERIFY INDEXES

SHOW INDEX FROM evidence;


-- 9. VERIFY EVIDENCE RECORD COUNTS

SELECT
    COUNT(*) AS total_evidence_records,

    SUM(fir_id IS NULL) AS unlinked_evidence,

    SUM(fir_id IS NOT NULL) AS linked_evidence,

    SUM(link_status = 'UNLINKED') AS unlinked_status_count,

    SUM(link_status = 'SUGGESTED') AS suggested_status_count,

    SUM(link_status = 'VERIFIED') AS verified_status_count,

    SUM(link_status = 'REJECTED') AS rejected_status_count

FROM evidence;


-- 10. MIGRATION COMPLETED

SELECT
    'Unlinked Evidence Migration Completed Successfully'
    AS migration_result;
