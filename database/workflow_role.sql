-- Run against the schema you want to grant on (works in PowerShell and bash):
--   mysql -u root -p <database> -e "source database/workflow_role.sql"
-- Object names are unqualified on purpose, so any database name works.
CREATE ROLE IF NOT EXISTS 'lf_workflow';
GRANT EXECUTE ON PROCEDURE sp_assign_pair TO 'lf_workflow';
GRANT EXECUTE ON PROCEDURE sp_cancel_assignment TO 'lf_workflow';
GRANT EXECUTE ON PROCEDURE sp_reassign TO 'lf_workflow';
GRANT EXECUTE ON PROCEDURE sp_submit_annotation TO 'lf_workflow';
GRANT EXECUTE ON PROCEDURE sp_resolve_review TO 'lf_workflow';
GRANT EXECUTE ON PROCEDURE sp_reopen_review TO 'lf_workflow';

-- Read-only reporting role. No access to accounts or hidden reference answers.
CREATE ROLE IF NOT EXISTS 'lf_readonly';
GRANT SELECT ON Project TO 'lf_readonly';
GRANT SELECT ON Dataset TO 'lf_readonly';
GRANT SELECT ON Label TO 'lf_readonly';
GRANT SELECT ON DatasetVersion TO 'lf_readonly';
GRANT SELECT ON VersionItem TO 'lf_readonly';
GRANT SELECT ON ImageWorkflow TO 'lf_readonly';
GRANT SELECT ON PublishedDecision TO 'lf_readonly';
GRANT SELECT ON DailyProjectApproval TO 'lf_readonly';

-- To use a role: GRANT 'lf_readonly' TO 'someone'@'localhost';
--                SET DEFAULT ROLE 'lf_readonly' TO 'someone'@'localhost';
