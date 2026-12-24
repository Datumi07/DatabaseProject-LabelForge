-- Run in the selected demo schema after seed_workflow. Only session variables change.
-- Check that both requested versions appear in the second result before comparing.
SET @dataset = 1, @v_old = 1, @v_new = 2;

-- Workflow totals include hidden reference tasks. Only ordinary approvals can ship.
SELECT w.workflow_status, COUNT(*) AS images, COUNT(r.image_no) AS reference_images,
       SUM(w.workflow_status='APPROVED' AND r.image_no IS NULL) AS ordinary_approvals
FROM ImageWorkflow w LEFT JOIN ReferenceItem r USING (dataset_id, image_no)
WHERE w.dataset_id=@dataset
GROUP BY w.workflow_status ORDER BY w.workflow_status;

-- A sealed release can be empty. Retain its header and count only real items.
SELECT v.version_no, COUNT(i.image_no) AS exported, COUNT(r.image_no) AS leaked_references,
       LOWER(HEX(v.csv_sha256)) AS csv_digest
FROM DatasetVersion v LEFT JOIN VersionItem i USING (dataset_id, version_no)
LEFT JOIN ReferenceItem r ON r.dataset_id=i.dataset_id AND r.image_no=i.image_no
WHERE v.dataset_id=@dataset AND v.published_at IS NOT NULL
GROUP BY v.dataset_id, v.version_no, v.csv_sha256 ORDER BY v.version_no;

-- Compare the union of keys so images missing on either side are visible.
WITH old_items AS (
    SELECT * FROM PublishedDecision WHERE dataset_id=@dataset AND version_no=@v_old
), new_items AS (
    SELECT * FROM PublishedDecision WHERE dataset_id=@dataset AND version_no=@v_new
), all_keys AS (
    SELECT image_no FROM old_items UNION SELECT image_no FROM new_items
)
SELECT k.image_no, CASE WHEN a.image_no IS NULL THEN 'ADDED'
                        WHEN b.image_no IS NULL THEN 'REMOVED' ELSE 'CHANGED' END AS change_kind,
       a.revision_no AS old_revision, b.revision_no AS new_revision,
       a.exported_label AS old_label, b.exported_label AS new_label,
       a.decision_source AS old_source, b.decision_source AS new_source
FROM all_keys k LEFT JOIN old_items a USING (image_no) LEFT JOIN new_items b USING (image_no)
WHERE a.image_no IS NULL OR b.image_no IS NULL OR a.revision_no<>b.revision_no
   OR CAST(a.exported_label AS BINARY)<>CAST(b.exported_label AS BINARY)
   OR a.decision_source<>b.decision_source
ORDER BY k.image_no;

-- Daily production decisions cover all datasets in the selected project.
SELECT project_id, activity_date, initial_approvals, corrections
FROM DailyProjectApproval
WHERE project_id = (SELECT project_id FROM Dataset WHERE dataset_id=@dataset)
ORDER BY activity_date;
