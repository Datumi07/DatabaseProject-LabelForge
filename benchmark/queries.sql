SELECT image_no,case_no,opened_at FROM ReviewCase
WHERE dataset_id=%s AND open_marker=1 ORDER BY opened_at,image_no,case_no;

SELECT image_no,case_no,opened_at FROM ReviewCase
WHERE dataset_id=%s AND open_marker=1 ORDER BY opened_at,image_no,case_no LIMIT 50;

SELECT c.dataset_id,c.image_no,c.case_no,c.case_type,c.opened_at,c.resolved_at,
       c.reviewer_id,c.decision_reason,n1.label_id AS first_label_id,n2.label_id AS second_label_id,
       prior.label_id AS previous_label_id,decision.label_id AS approved_label_id
FROM ReviewCase c
JOIN Assignment a1 ON a1.dataset_id=c.dataset_id AND a1.image_no=c.image_no
    AND a1.slot_no=1 AND a1.live_marker=1
JOIN Assignment a2 ON a2.dataset_id=c.dataset_id AND a2.image_no=c.image_no
    AND a2.slot_no=2 AND a2.live_marker=1
JOIN Annotation n1 ON n1.assignment_id=a1.assignment_id
JOIN Annotation n2 ON n2.assignment_id=a2.assignment_id
JOIN Image i ON i.dataset_id=c.dataset_id AND i.image_no=c.image_no
LEFT JOIN LabelRevision decision ON decision.dataset_id=c.dataset_id
    AND decision.image_no=c.image_no AND decision.case_no=c.case_no
LEFT JOIN LabelRevision prior ON prior.dataset_id=c.dataset_id AND prior.image_no=c.image_no
    AND prior.revision_no=COALESCE(decision.revision_no-1,i.last_revision_no)
WHERE c.dataset_id=%s AND (NOT %s OR c.open_marker=1)
  AND (%s IS NULL OR c.image_no=%s) AND (%s OR (a1.annotator_id<>%s AND a2.annotator_id<>%s))
ORDER BY c.opened_at,c.image_no,c.case_no;
