# LabelForge project report

VinUniversity · COMP3030 · Fall 2026

## Can we correct a label without changing an earlier dataset?

We tested this question with two releases of Vietnamese traffic signs. Both releases contained 323 images in the reviewed demo. A row-by-row comparison still found three differences. The count alone would have missed all three.

## Data and method

![LabelForge entity relationships and keys](erd.png)

[Vector ERD](erd.svg) · [Relational schema and 3NF analysis](erd-and-relational-schema.md)

The `DailyProjectApproval` view counts first approvals and later corrections per project and UTC day. It excludes hidden reference tasks from both counts. The workflow totals below include all tasks and describe current state.

We used the [Vietnam Traffic Sign dataset](https://huggingface.co/datasets/thanhhiepvos/vietnam_traffic_sign/tree/d869116a5f89e9ba2aa36b1c0582a39c310e3d0c/archive) by thanhhiepvos under [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). The [preparation scripts](../data/preparation/) crop YOLO boxes, filter small and duplicate crops, assign local numbers and save PNG files. Each bundle contains 400 images across 12 classes. One bundle includes 40 reference answers. The other contains none.

The [seed script](../data/seed_workflow.py) simulates submissions, disagreement, reassignment and correction through the database procedures. It deliberately creates a wrong agreement. These outcomes test the software. They cannot estimate how often human annotators make mistakes.

The [design document](design.md) explains why the system keeps votes, approvals and releases separately. The [DDL](../database/schema.sql) defines integrity rules, and the [publisher](../backend/releases.py) freezes the selected revision and label text before sealing the release.

## Results on fresh databases

| Input | Approved | In review | In progress | Assigned | Vacant | V1 rows | V2 rows |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| No reference answers | 359 | 11 | 10 | 10 | 10 | 359 | 359 |
| 40 reference answers | 363 | 10 | 9 | 9 | 9 | 323 | 323 |

In the second run, all 40 reference images had approvals. They counted toward work completed, but the publisher excluded them. The 363 approvals therefore produced 323 exported rows. No reference appeared in either release.

| Image | V1 | V2 | Explanation |
| --- | --- | --- | --- |
| 2 | Automatic approval, revision 1 | Correction, revision 2 | A reviewer corrected an agreement. |
| 4 | Included | Absent | A correction was still open. The image remained in the database. |
| 400 | Absent | Included | Both votes arrived after V1. |

After publishing V2, the seed script exported V1 again and compared the complete bytes with the original. The check passed on both bundles. The [SQL comparison](../database/demo_checks.sql) independently returned the same three changes. In a separate browser exercise on the reviewed database, an annotator submitted a vote on image 8 and a reviewer resolved image 6. The manager published V3 with 324 rows and zero references. V1 and V2 retained 323 rows each.

## Review queue query

**Original index.** We ran [EXPLAIN ANALYZE](../database/review_queue_plan.sql) twice on the same 400-image database without references. The first query ignored the queue index. The second allowed MySQL to choose the plan. Both returned the same 11 open cases.

| Access path | Rows from the lookup | Rows after filtering | Time to last row at the sort |
| --- | ---: | ---: | ---: |
| Primary key by dataset | 59 | 11 | 0.261 ms |
| Covering review_queue index | 11 | 11 | 0.0243 ms |

The original index started with the open marker and opening time. Both plans sorted the results. These timings come from one local run on MySQL 8.4.13. Cache state and query order can affect them.

**Current index.** We repeated the query on MySQL 8.4.11 with four synthetic datasets, each containing 100 review cases with 11 open. Ignoring the index read 100 rows for the selected dataset and sorted the 11 matches. MySQL chose a covering lookup on `review_queue(dataset_id, open_marker, opened_at, image_no, case_no)` using both equality filters. It read 11 rows without a separate sort. Both experiments isolate case lookup and exclude API joins, network and browser costs.

## Verification and limits

The [API suite](../tests/test_api.py) and [release suite](../tests/test_releases.py) passed all 25 tests on MySQL 8.4.11 and Python 3.13. Coverage includes concurrent submissions, cancellation races, account and membership audit events, binary credentials, index order, daily counts and reference exclusion. The earlier [frontend suite](../frontend/tests/api.test.ts) passed all 13 checks separately on the color demo and both photo bundles using Node 24, pnpm 11.25 and Python 3.12. The live photo test requested all 400 PNGs.

The color demo runs without external images. Reproducing the exact photo counts requires the same prepared bundle and reference list. A fresh download can produce a different selection. The evaluation does not cover production load, all browsers or real annotation accuracy. See the [reproduction guide](../README.md#run-labelforge-locally) and [live walkthrough](demo.md).
