-- Run once in an empty MySQL 8.0.30+ database with strict SQL mode.
SET NAMES utf8mb4;
SET time_zone = '+00:00';

CREATE TABLE AppUser (
    user_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    email VARCHAR(254) COLLATE utf8mb4_0900_as_ci NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    is_admin TINYINT UNSIGNED NOT NULL DEFAULT 0 CHECK (is_admin IN (0,1)),
    is_active TINYINT UNSIGNED NOT NULL DEFAULT 1 CHECK (is_active IN (0,1))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE Project (
    project_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(160) NOT NULL CHECK (CHAR_LENGTH(TRIM(name)) > 0),
    audit_rate DECIMAL(5,4) NOT NULL CHECK (audit_rate BETWEEN 0 AND 1),
    status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','ARCHIVED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

CREATE TABLE ProjectMember (
    project_id BIGINT UNSIGNED NOT NULL,
    user_id BIGINT UNSIGNED NOT NULL,
    project_role VARCHAR(16) NOT NULL CHECK (project_role IN ('MANAGER','ANNOTATOR','REVIEWER')),
    PRIMARY KEY (project_id, user_id),
    FOREIGN KEY (project_id) REFERENCES Project(project_id),
    FOREIGN KEY (user_id) REFERENCES AppUser(user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

CREATE TABLE Dataset (
    dataset_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    project_id BIGINT UNSIGNED NOT NULL,
    name VARCHAR(160) NOT NULL CHECK (CHAR_LENGTH(TRIM(name)) > 0),
    status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','ARCHIVED')),
    last_image_no INT UNSIGNED NOT NULL DEFAULT 0,
    last_version_no INT UNSIGNED NOT NULL DEFAULT 0,
    FOREIGN KEY (project_id) REFERENCES Project(project_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

CREATE TABLE Label (
    label_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    project_id BIGINT UNSIGNED NOT NULL,
    label_name VARCHAR(128) COLLATE utf8mb4_0900_as_ci NOT NULL CHECK (CHAR_LENGTH(TRIM(label_name)) > 0),
    is_active TINYINT UNSIGNED NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
    UNIQUE (project_id, label_name),
    FOREIGN KEY (project_id) REFERENCES Project(project_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE Image (
    dataset_id BIGINT UNSIGNED NOT NULL,
    image_no INT UNSIGNED NOT NULL DEFAULT 0 CHECK (image_no > 0),
    file_path VARCHAR(1024) NOT NULL CHECK (CHAR_LENGTH(TRIM(file_path)) > 0),
    file_sha256 BINARY(32) NOT NULL,
    last_case_no INT UNSIGNED NOT NULL DEFAULT 0,
    last_revision_no INT UNSIGNED NOT NULL DEFAULT 0,
    PRIMARY KEY (dataset_id, image_no),
    FOREIGN KEY (dataset_id) REFERENCES Dataset(dataset_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE Assignment (
    assignment_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    dataset_id BIGINT UNSIGNED NOT NULL,
    image_no INT UNSIGNED NOT NULL,
    slot_no TINYINT UNSIGNED NOT NULL CHECK (slot_no IN (1,2)),
    annotator_id BIGINT UNSIGNED NOT NULL,
    assigned_by BIGINT UNSIGNED NOT NULL,
    assigned_at DATETIME(6) NOT NULL DEFAULT (UTC_TIMESTAMP(6)),
    cancelled_at DATETIME(6),
    cancelled_by BIGINT UNSIGNED,
    cancel_reason VARCHAR(512),
    live_marker TINYINT GENERATED ALWAYS AS (IF(cancelled_at IS NULL, 1, NULL)) VIRTUAL,
    UNIQUE (dataset_id, image_no, slot_no, live_marker),
    UNIQUE (dataset_id, image_no, annotator_id, live_marker),
    FOREIGN KEY (dataset_id, image_no) REFERENCES Image(dataset_id, image_no),
    FOREIGN KEY (annotator_id) REFERENCES AppUser(user_id),
    FOREIGN KEY (assigned_by) REFERENCES AppUser(user_id),
    FOREIGN KEY (cancelled_by) REFERENCES AppUser(user_id),
    CHECK ((cancelled_at IS NULL AND cancelled_by IS NULL AND cancel_reason IS NULL)
        OR (cancelled_at IS NOT NULL AND cancelled_by IS NOT NULL AND cancel_reason IS NOT NULL
            AND cancelled_at >= assigned_at AND CHAR_LENGTH(TRIM(cancel_reason)) > 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE Annotation (
    assignment_id BIGINT UNSIGNED PRIMARY KEY,
    label_id BIGINT UNSIGNED NOT NULL,
    submitted_at DATETIME(6) NOT NULL DEFAULT (UTC_TIMESTAMP(6)),
    FOREIGN KEY (assignment_id) REFERENCES Assignment(assignment_id),
    FOREIGN KEY (label_id) REFERENCES Label(label_id)
) ENGINE=InnoDB;

CREATE TABLE ReferenceItem (
    dataset_id BIGINT UNSIGNED NOT NULL,
    image_no INT UNSIGNED NOT NULL,
    verified_label_id BIGINT UNSIGNED NOT NULL,
    PRIMARY KEY (dataset_id, image_no),
    FOREIGN KEY (dataset_id, image_no) REFERENCES Image(dataset_id, image_no),
    FOREIGN KEY (verified_label_id) REFERENCES Label(label_id)
) ENGINE=InnoDB;

CREATE TABLE ReviewCase (
    dataset_id BIGINT UNSIGNED NOT NULL,
    image_no INT UNSIGNED NOT NULL,
    case_no INT UNSIGNED NOT NULL DEFAULT 0 CHECK (case_no > 0),
    case_type VARCHAR(16) NOT NULL CHECK (case_type IN ('DISPUTE','AUDIT','CORRECTION')),
    opened_at DATETIME(6) NOT NULL DEFAULT (UTC_TIMESTAMP(6)),
    reviewer_id BIGINT UNSIGNED,
    resolved_at DATETIME(6),
    decision_reason VARCHAR(512),
    open_marker TINYINT GENERATED ALWAYS AS (IF(resolved_at IS NULL, 1, NULL)) VIRTUAL,
    PRIMARY KEY (dataset_id, image_no, case_no),
    UNIQUE (dataset_id, image_no, open_marker),
    INDEX review_queue (open_marker, opened_at, dataset_id, image_no),
    FOREIGN KEY (dataset_id, image_no) REFERENCES Image(dataset_id, image_no),
    FOREIGN KEY (reviewer_id) REFERENCES AppUser(user_id),
    CHECK ((resolved_at IS NULL AND reviewer_id IS NULL AND decision_reason IS NULL)
        OR (resolved_at IS NOT NULL AND reviewer_id IS NOT NULL AND decision_reason IS NOT NULL
            AND resolved_at >= opened_at AND CHAR_LENGTH(TRIM(decision_reason)) > 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

CREATE TABLE LabelRevision (
    dataset_id BIGINT UNSIGNED NOT NULL,
    image_no INT UNSIGNED NOT NULL,
    revision_no INT UNSIGNED NOT NULL DEFAULT 0 CHECK (revision_no > 0),
    label_id BIGINT UNSIGNED NOT NULL,
    case_no INT UNSIGNED,
    approved_at DATETIME(6) NOT NULL DEFAULT (UTC_TIMESTAMP(6)),
    PRIMARY KEY (dataset_id, image_no, revision_no),
    UNIQUE (dataset_id, image_no, case_no),
    FOREIGN KEY (dataset_id, image_no) REFERENCES Image(dataset_id, image_no),
    FOREIGN KEY (label_id) REFERENCES Label(label_id),
    FOREIGN KEY (dataset_id, image_no, case_no) REFERENCES ReviewCase(dataset_id, image_no, case_no)
) ENGINE=InnoDB;

CREATE TABLE DatasetVersion (
    dataset_id BIGINT UNSIGNED NOT NULL,
    version_no INT UNSIGNED NOT NULL DEFAULT 0 CHECK (version_no > 0),
    published_by BIGINT UNSIGNED NOT NULL,
    published_at DATETIME(6),
    csv_sha256 BINARY(32),
    PRIMARY KEY (dataset_id, version_no),
    FOREIGN KEY (dataset_id) REFERENCES Dataset(dataset_id),
    FOREIGN KEY (published_by) REFERENCES AppUser(user_id),
    CHECK ((published_at IS NULL) = (csv_sha256 IS NULL))
) ENGINE=InnoDB;

CREATE TABLE VersionItem (
    dataset_id BIGINT UNSIGNED NOT NULL,
    version_no INT UNSIGNED NOT NULL,
    image_no INT UNSIGNED NOT NULL,
    revision_no INT UNSIGNED NOT NULL,
    exported_label VARCHAR(128) NOT NULL CHECK (CHAR_LENGTH(TRIM(exported_label)) > 0),
    PRIMARY KEY (dataset_id, version_no, image_no),
    FOREIGN KEY (dataset_id, version_no) REFERENCES DatasetVersion(dataset_id, version_no),
    FOREIGN KEY (dataset_id, image_no, revision_no) REFERENCES LabelRevision(dataset_id, image_no, revision_no)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE AuditLog (
    log_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    actor_id BIGINT UNSIGNED,
    action VARCHAR(64) NOT NULL,
    entity_type VARCHAR(32) NOT NULL,
    entity_key VARCHAR(128) NOT NULL,
    detail TEXT NOT NULL,
    occurred_at DATETIME(6) NOT NULL DEFAULT (UTC_TIMESTAMP(6)),
    FOREIGN KEY (actor_id) REFERENCES AppUser(user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

DELIMITER $$

-- Local IDs are allocated under the parent row lock. The counter and insert
-- commit together. Zero is the input sentinel and never a stored key.
CREATE TRIGGER dataset_guard BEFORE UPDATE ON Dataset FOR EACH ROW
BEGIN
    IF NEW.dataset_id <> OLD.dataset_id OR NEW.project_id <> OLD.project_id
       OR NEW.last_image_no < OLD.last_image_no OR NEW.last_version_no < OLD.last_version_no THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Dataset owner, identity and allocated numbers are permanent';
    END IF;
END$$

CREATE TRIGGER label_guard BEFORE UPDATE ON Label FOR EACH ROW
BEGIN
    IF NEW.project_id <> OLD.project_id OR NEW.label_id <> OLD.label_id THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Label owner and identity are permanent';
    END IF;
END$$

CREATE TRIGGER image_guard BEFORE UPDATE ON Image FOR EACH ROW
BEGIN
    IF NEW.dataset_id <> OLD.dataset_id OR NEW.image_no <> OLD.image_no
       OR NEW.file_sha256 <> OLD.file_sha256
       OR NEW.last_case_no < OLD.last_case_no OR NEW.last_revision_no < OLD.last_revision_no THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Image identity, digest and allocated numbers are permanent';
    END IF;
END$$

-- Lock both catalog rows until the referencing transaction finishes.
CREATE PROCEDURE require_project_label(IN p_dataset BIGINT UNSIGNED, IN p_label BIGINT UNSIGNED)
BEGIN
    DECLARE valid_label BIGINT UNSIGNED DEFAULT NULL;
    SELECT l.label_id INTO valid_label
    FROM Dataset d JOIN Label l ON l.project_id = d.project_id
    WHERE d.dataset_id = p_dataset AND l.label_id = p_label AND l.is_active = 1
    FOR SHARE;
    IF valid_label IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Expected an active label in the dataset project';
    END IF;
END$$

CREATE TRIGGER annotation_validate BEFORE INSERT ON Annotation FOR EACH ROW
BEGIN
    DECLARE owner_dataset BIGINT UNSIGNED;
    SELECT dataset_id INTO owner_dataset FROM Assignment
    WHERE assignment_id = NEW.assignment_id AND cancelled_at IS NULL FOR UPDATE;
    IF owner_dataset IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Expected a live assignment';
    END IF;
    CALL require_project_label(owner_dataset, NEW.label_id);
END$$

CREATE TRIGGER assignment_cancel BEFORE UPDATE ON Assignment FOR EACH ROW
BEGIN
    IF OLD.cancelled_at IS NOT NULL OR NEW.cancelled_at IS NULL
       OR NEW.assignment_id <> OLD.assignment_id OR NEW.dataset_id <> OLD.dataset_id
       OR NEW.image_no <> OLD.image_no OR NEW.slot_no <> OLD.slot_no
       OR NEW.annotator_id <> OLD.annotator_id OR NEW.assigned_by <> OLD.assigned_by
       OR NEW.assigned_at <> OLD.assigned_at
       OR EXISTS (SELECT 1 FROM Annotation WHERE assignment_id = OLD.assignment_id FOR SHARE) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Only a pending assignment can be cancelled';
    END IF;
END$$

CREATE TRIGGER reference_validate BEFORE INSERT ON ReferenceItem FOR EACH ROW
BEGIN
    CALL require_project_label(NEW.dataset_id, NEW.verified_label_id);
    IF EXISTS (SELECT 1 FROM Assignment WHERE dataset_id = NEW.dataset_id
               AND image_no = NEW.image_no FOR SHARE) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Register reference answers before assignment';
    END IF;
END$$

CREATE TRIGGER review_resolve BEFORE UPDATE ON ReviewCase FOR EACH ROW
BEGIN
    IF OLD.resolved_at IS NOT NULL OR NEW.resolved_at IS NULL
       OR NEW.dataset_id <> OLD.dataset_id OR NEW.image_no <> OLD.image_no
       OR NEW.case_no <> OLD.case_no OR NEW.case_type <> OLD.case_type OR NEW.opened_at <> OLD.opened_at THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Only resolution of an open case is allowed';
    END IF;
    IF EXISTS (SELECT 1 FROM Assignment a JOIN Annotation n USING (assignment_id)
               WHERE a.dataset_id = OLD.dataset_id AND a.image_no = OLD.image_no
                 AND a.annotator_id = NEW.reviewer_id FOR SHARE) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Annotators cannot review their own submissions';
    END IF;
END$$

CREATE TRIGGER allocate_image_no BEFORE INSERT ON Image FOR EACH ROW
BEGIN
    DECLARE allocated INT UNSIGNED;
    IF NEW.image_no <> 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Omit image_no to allocate it';
    END IF;
    UPDATE Dataset SET last_image_no = last_image_no + 1
    WHERE dataset_id = NEW.dataset_id AND last_image_no < 4294967295;
    IF ROW_COUNT() <> 1 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Missing Dataset or exhausted image numbers';
    END IF;
    SELECT last_image_no INTO allocated FROM Dataset
    WHERE dataset_id = NEW.dataset_id FOR UPDATE;
    SET NEW.image_no = allocated;
END$$

CREATE TRIGGER allocate_case_no BEFORE INSERT ON ReviewCase FOR EACH ROW
BEGIN
    DECLARE allocated INT UNSIGNED;
    IF NEW.case_no <> 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Omit case_no to allocate it';
    END IF;
    IF NEW.resolved_at IS NOT NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'New cases must start open';
    END IF;
    UPDATE Image SET last_case_no = last_case_no + 1
    WHERE dataset_id = NEW.dataset_id AND image_no = NEW.image_no AND last_case_no < 4294967295;
    IF ROW_COUNT() <> 1 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Missing Image or exhausted case numbers';
    END IF;
    SELECT last_case_no INTO allocated FROM Image
    WHERE dataset_id = NEW.dataset_id AND image_no = NEW.image_no FOR UPDATE;
    SET NEW.case_no = allocated;
END$$

CREATE TRIGGER allocate_revision_no BEFORE INSERT ON LabelRevision FOR EACH ROW
BEGIN
    DECLARE allocated INT UNSIGNED;
    IF NEW.revision_no <> 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Omit revision_no to allocate it';
    END IF;
    CALL require_project_label(NEW.dataset_id, NEW.label_id);
    IF NEW.case_no IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM ReviewCase WHERE dataset_id = NEW.dataset_id AND image_no = NEW.image_no
        AND case_no = NEW.case_no AND resolved_at IS NOT NULL FOR SHARE
    ) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Expected a resolved case for this image';
    END IF;
    UPDATE Image SET last_revision_no = last_revision_no + 1
    WHERE dataset_id = NEW.dataset_id AND image_no = NEW.image_no AND last_revision_no < 4294967295;
    IF ROW_COUNT() <> 1 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Missing Image or exhausted revision numbers';
    END IF;
    SELECT last_revision_no INTO allocated FROM Image
    WHERE dataset_id = NEW.dataset_id AND image_no = NEW.image_no FOR UPDATE;
    SET NEW.revision_no = allocated;
    IF NEW.case_no IS NULL AND allocated <> 1 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Only the first revision may be automatic';
    END IF;
END$$

CREATE TRIGGER allocate_version_no BEFORE INSERT ON DatasetVersion FOR EACH ROW
BEGIN
    DECLARE allocated INT UNSIGNED;
    IF NEW.version_no <> 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Omit version_no to allocate it';
    END IF;
    IF NEW.published_at IS NOT NULL OR NEW.csv_sha256 IS NOT NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'New versions must start unsealed';
    END IF;
    UPDATE Dataset SET last_version_no = last_version_no + 1
    WHERE dataset_id = NEW.dataset_id AND last_version_no < 4294967295;
    IF ROW_COUNT() <> 1 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Missing Dataset or exhausted version numbers';
    END IF;
    SELECT last_version_no INTO allocated FROM Dataset
    WHERE dataset_id = NEW.dataset_id FOR UPDATE;
    SET NEW.version_no = allocated;
END$$

-- Run inside the caller's transaction. Only the definer needs permission
-- to take the exclusive dataset lock and create an unsealed header.
CREATE PROCEDURE sp_begin_version(IN p_dataset BIGINT UNSIGNED, IN p_actor BIGINT UNSIGNED)
SQL SECURITY DEFINER
BEGIN
    DECLARE owner_project BIGINT UNSIGNED;
    SELECT project_id INTO owner_project FROM Dataset
    WHERE dataset_id = p_dataset AND status = 'ACTIVE' FOR UPDATE;
    IF owner_project IS NULL OR NOT EXISTS (
        SELECT 1 FROM ProjectMember m
        JOIN Project p USING (project_id)
        JOIN AppUser u USING (user_id)
        WHERE m.project_id = owner_project AND m.user_id = p_actor
          AND m.project_role = 'MANAGER' AND u.is_active = 1 AND p.status = 'ACTIVE'
        FOR SHARE
    ) THEN
        SIGNAL SQLSTATE '45000' SET MYSQL_ERRNO = 30001, MESSAGE_TEXT = 'Active dataset manager required';
    END IF;

    INSERT INTO DatasetVersion (dataset_id, published_by) VALUES (p_dataset, p_actor);
    SELECT last_version_no FROM Dataset WHERE dataset_id = p_dataset FOR UPDATE;
END$$

CREATE TRIGGER version_seal BEFORE UPDATE ON DatasetVersion FOR EACH ROW
BEGIN
    IF OLD.published_at IS NOT NULL OR NEW.published_at IS NULL OR NEW.csv_sha256 IS NULL
       OR NEW.dataset_id <> OLD.dataset_id OR NEW.version_no <> OLD.version_no
       OR NEW.published_by <> OLD.published_by THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Only a single version seal is allowed';
    END IF;
END$$

CREATE TRIGGER item_insert BEFORE INSERT ON VersionItem FOR EACH ROW
BEGIN
    DECLARE unsealed BOOLEAN DEFAULT FALSE;
    SELECT published_at IS NULL INTO unsealed FROM DatasetVersion
    WHERE dataset_id = NEW.dataset_id AND version_no = NEW.version_no FOR UPDATE;
    IF NOT unsealed THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Expected an unsealed version';
    END IF;
END$$

CREATE TRIGGER annotation_no_update BEFORE UPDATE ON Annotation FOR EACH ROW
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Annotation history forbids UPDATE'$$

CREATE TRIGGER annotation_no_delete BEFORE DELETE ON Annotation FOR EACH ROW
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Annotation history forbids DELETE'$$

CREATE TRIGGER assignment_no_delete BEFORE DELETE ON Assignment FOR EACH ROW
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Assignment history forbids DELETE'$$

CREATE TRIGGER reviewcase_no_delete BEFORE DELETE ON ReviewCase FOR EACH ROW
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ReviewCase history forbids DELETE'$$

CREATE TRIGGER labelrevision_no_update BEFORE UPDATE ON LabelRevision FOR EACH ROW
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'LabelRevision history forbids UPDATE'$$

CREATE TRIGGER labelrevision_no_delete BEFORE DELETE ON LabelRevision FOR EACH ROW
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'LabelRevision history forbids DELETE'$$

CREATE TRIGGER auditlog_no_update BEFORE UPDATE ON AuditLog FOR EACH ROW
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'AuditLog history forbids UPDATE'$$

CREATE TRIGGER auditlog_no_delete BEFORE DELETE ON AuditLog FOR EACH ROW
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'AuditLog history forbids DELETE'$$

CREATE TRIGGER referenceitem_no_update BEFORE UPDATE ON ReferenceItem FOR EACH ROW
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ReferenceItem history forbids UPDATE'$$

CREATE TRIGGER referenceitem_no_delete BEFORE DELETE ON ReferenceItem FOR EACH ROW
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ReferenceItem history forbids DELETE'$$

CREATE TRIGGER versionitem_no_update BEFORE UPDATE ON VersionItem FOR EACH ROW
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'VersionItem history forbids UPDATE'$$

CREATE TRIGGER versionitem_no_delete BEFORE DELETE ON VersionItem FOR EACH ROW
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'VersionItem history forbids DELETE'$$

CREATE TRIGGER datasetversion_no_delete BEFORE DELETE ON DatasetVersion FOR EACH ROW
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'DatasetVersion history forbids DELETE'$$

DELIMITER ;

-- Decision provenance is immutable through the revision and its resolved case.
CREATE VIEW PublishedDecision AS
SELECT i.dataset_id, i.version_no, i.image_no, i.revision_no, i.exported_label,
       img.file_sha256, COALESCE(c.case_type, 'AUTOMATIC') AS decision_source
FROM VersionItem i
JOIN DatasetVersion v USING (dataset_id, version_no)
JOIN Image img USING (dataset_id, image_no)
JOIN LabelRevision r USING (dataset_id, image_no, revision_no)
LEFT JOIN ReviewCase c USING (dataset_id, image_no, case_no)
WHERE v.published_at IS NOT NULL;
