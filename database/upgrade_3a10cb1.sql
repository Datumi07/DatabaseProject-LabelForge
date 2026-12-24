-- Run once as the schema owner on a backed-up 3a10cb1 installation with writes paused.
-- MySQL DDL commits implicitly. New databases use schema.sql alone.
-- Fail on truncation when changing from characters to bytes.
SET @previous_sql_mode = @@SESSION.sql_mode;
SET SESSION sql_mode = CONCAT_WS(',', @@SESSION.sql_mode, 'STRICT_ALL_TABLES');
ALTER TABLE AppUser
    MODIFY password_hash VARBINARY(255) NOT NULL,
    ADD password_iv BINARY(16) NULL AFTER password_hash;
SET SESSION sql_mode = @previous_sql_mode;

ALTER TABLE ReviewCase
    DROP INDEX review_queue,
    ADD INDEX review_queue (dataset_id, open_marker, opened_at, image_no, case_no);

-- Count decisions by UTC approval day, including every subsequent revision.
CREATE VIEW DailyProjectApproval AS
SELECT d.project_id, DATE(r.approved_at) AS activity_date,
       COUNT(IF(r.revision_no = 1, 1, NULL)) AS initial_approvals,
       COUNT(IF(r.revision_no > 1, 1, NULL)) AS corrections
FROM LabelRevision r
JOIN Dataset d USING (dataset_id)
WHERE NOT EXISTS (
    SELECT 1 FROM ReferenceItem ref
    WHERE ref.dataset_id = r.dataset_id AND ref.image_no = r.image_no
)
GROUP BY d.project_id, DATE(r.approved_at);

DROP TRIGGER membership_insert;
DROP TRIGGER membership_update;
DROP TRIGGER membership_delete;

DELIMITER $$

-- The API sets @lf_actor on this connection. Bootstrap and seed sessions may leave it NULL.
CREATE TRIGGER user_insert AFTER INSERT ON AppUser FOR EACH ROW
    INSERT INTO AuditLog(actor_id,action,entity_type,entity_key,detail)
    VALUES(@lf_actor,'USER_CREATED','AppUser',NEW.user_id,CONCAT('is_active=',NEW.is_active))$$

CREATE TRIGGER user_update AFTER UPDATE ON AppUser FOR EACH ROW
BEGIN
    IF OLD.is_active <> NEW.is_active THEN
        INSERT INTO AuditLog(actor_id,action,entity_type,entity_key,detail)
        VALUES(@lf_actor,IF(NEW.is_active=1,'USER_ACTIVATED','USER_DEACTIVATED'),
               'AppUser',NEW.user_id,CONCAT('is_active=',NEW.is_active));
    END IF;
END$$

CREATE TRIGGER membership_insert AFTER INSERT ON ProjectMember FOR EACH ROW
    INSERT INTO AuditLog(actor_id,action,entity_type,entity_key,detail)
    VALUES(@lf_actor,'MEMBER_GRANTED','ProjectMember',CONCAT(NEW.project_id,'/',NEW.user_id),
           NEW.project_role)$$

CREATE TRIGGER membership_update AFTER UPDATE ON ProjectMember FOR EACH ROW
    INSERT INTO AuditLog(actor_id,action,entity_type,entity_key,detail)
    VALUES(@lf_actor,'MEMBER_UPDATED','ProjectMember',CONCAT(NEW.project_id,'/',NEW.user_id),
           CONCAT(OLD.project_role,' -> ',NEW.project_role))$$

CREATE TRIGGER membership_delete AFTER DELETE ON ProjectMember FOR EACH ROW
    INSERT INTO AuditLog(actor_id,action,entity_type,entity_key,detail)
    VALUES(@lf_actor,'MEMBER_REVOKED','ProjectMember',CONCAT(OLD.project_id,'/',OLD.user_id),
           OLD.project_role)$$

DELIMITER ;
