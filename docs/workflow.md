# MySQL workflow calls

Install database/schema.sql once in an empty MySQL 8.0.30+ schema. Existing installations need a fresh development database or a migration. Keep old data until verified. Each call below owns its transaction. Use an idle connection with autocommit enabled, consume all results, and pass the authenticated user ID as actor from the trusted API. Never trust actor IDs in a request body. The separate sp_begin_version routine runs inside the Python publisher transaction.

| Procedure | Arguments after dataset_id, image_no, actor |
| --- | --- |
| sp_assign_pair | first_annotator, second_annotator |
| sp_cancel_assignment | assignment_id, reason |
| sp_reassign | slot_no, replacement_annotator, reason |
| sp_submit_annotation | assignment_id, label_id |
| sp_resolve_review | case_no, label_id, reason |
| sp_reopen_review | reason |

Managers own the first three calls. Only the assigned annotator can submit. Reviewers open corrections and resolve cases. Use ImageWorkflow for derived status. An open correction takes priority over an earlier approval.

Use database/workflow_role.sql after replacing the schema name if needed. Grant the resulting role only to a dedicated backend account with no inherited table writes. Scope reads in the API. Do not grant helpers, base table writes, schema privileges or raw audit/reference reads to annotators. The publisher needs a separate trusted connection with the permissions in the design document. Workflow calls log actor and image key. Membership triggers log system events with the affected membership key.
