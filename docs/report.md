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

Each run used 150,000 disputes across 30 datasets. Each configuration received five warmups and 30 measurements per query. Times include local fetch and exclude HTTP and rendering.

| Query | Run | No queue index (ms) | Original (ms) | Dataset first (ms) |
|---|---:|---:|---:|---:|
| Open 500 | 1 | 2.662 | 2.459 | 1.163 |
| Open 500 | 2 | 2.189 | 2.276 | 0.998 |
| First 50 | 1 | 1.869 | 1.858 | 0.355 |
| First 50 | 2 | 1.484 | 1.705 | 0.335 |
| Joined 500 | 1 | 12.098 | 47.486 | 14.476 |
| Joined 500 | 2 | 9.920 | 40.741 | 8.091 |

The integrated first-page query took about 5.09 times as long with the original index as with the dataset-first index. The joined query beat the original index in both runs but beat the no-index baseline only in the second. See the [plans and measurements](../benchmark/final/README.md). Run `python scripts/check_report.py` to verify the 540 samples, medians and ordered result digests.

## Verification and limits

The [December 24 capture](final-checks.md) records 34 Python and 18 frontend passes at 9b87512. The current suite contains 35 Python and 18 frontend cases. The new competing-review test is outside that capture. An offline run covers three Python and 17 frontend cases. The remaining 32 database/API cases and one live web case require a running environment. Report passes and skips separately. The original grants capture predates the publisher column restriction.

Each history project reuses 400 photos in five datasets. Excluding 200 reference approvals gives 1,800 first approvals per project. The projects have 150 and 141 corrections across 632 and 639 active days respectively. These scripted votes test the workflow and cannot estimate human accuracy.

See the [reproduction instructions](reproduce.md), [test scope](test-plan.md) and [12-minute walkthrough](demo.md).
