-- Compare access paths on the same data without dropping any indexes.
-- This isolates queue retrieval before the API joins assignments and annotations.
SET @dataset = 1;
EXPLAIN ANALYZE
SELECT image_no, case_no, opened_at
FROM ReviewCase IGNORE INDEX (review_queue)
WHERE dataset_id=@dataset AND open_marker=1
ORDER BY opened_at, image_no, case_no;

EXPLAIN ANALYZE
SELECT image_no, case_no, opened_at
FROM ReviewCase
WHERE dataset_id=@dataset AND open_marker=1
ORDER BY opened_at, image_no, case_no;
