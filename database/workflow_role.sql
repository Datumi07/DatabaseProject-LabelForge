CREATE ROLE IF NOT EXISTS 'lf_workflow';
GRANT EXECUTE ON PROCEDURE labelforge.sp_assign_pair TO 'lf_workflow';
GRANT EXECUTE ON PROCEDURE labelforge.sp_cancel_assignment TO 'lf_workflow';
GRANT EXECUTE ON PROCEDURE labelforge.sp_reassign TO 'lf_workflow';
GRANT EXECUTE ON PROCEDURE labelforge.sp_submit_annotation TO 'lf_workflow';
GRANT EXECUTE ON PROCEDURE labelforge.sp_resolve_review TO 'lf_workflow';
GRANT EXECUTE ON PROCEDURE labelforge.sp_reopen_review TO 'lf_workflow';
