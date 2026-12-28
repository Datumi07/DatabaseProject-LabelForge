# LabelForge database design

VinUniversity · COMP3030 · Fall 2026

An image can have two matching submissions and still be wrong. LabelForge stores what people submitted, what the team approved and what each release contained as separate facts. The application supports one classification label per image.

## Design documents

| Component | Source | What to inspect |
| --- | --- | --- |
| Entity relationships | [Crow’s Foot ERD](erd-and-relational-schema.md#1-entity-relationships) | Participation, optional decisions and identifying relationships |
| Relational model | [Table definitions](erd-and-relational-schema.md#2-relational-schemas) | Primary keys, foreign keys, unique constraints and local counters |
| Normalization | [Functional dependencies and 3NF](erd-and-relational-schema.md#5-normalization-through-3nf) | [BCNF review](erd-and-relational-schema.md#bcnf-review), conditional keys and historical values |
| Executable DDL | [MySQL schema](../database/schema.sql) | Tables, triggers, procedures, views and indexes |
| Transaction boundaries | [Workflow calls](workflow.md) and [publisher](../backend/releases.py) | Who holds locks and who commits |

## Why the tables are separate

| Group | Relations | Design choice |
| --- | --- | --- |
| Access and catalog | AppUser, Project, ProjectMember, Dataset, Label, Image | A project role belongs to a membership. Two datasets can each contain image 1. |
| Evidence | Assignment, Annotation, ReferenceItem | A cancelled assignment stays in the history. A verified answer is separate from an ordinary vote. |
| Decisions | ReviewCase, LabelRevision | A case can remain open while an earlier approval exists. Resolving a correction adds a revision. |
| Release and history | DatasetVersion, VersionItem, AuditLog | Each item points to a particular revision and stores the text exported at that time. Events retain the actor where available. |

## What happens when two people submit at once?

1. The API derives the actor from the signed-in account. The submission procedure locks the image identified by the dataset and image number.
2. The procedure checks the assignment owner and records one annotation. The assignment ID serves as the annotation primary key.
3. A second writer waits for the same image lock. After the first commit, the second writer sees both votes and routes the pair once.
4. A disagreement opens a dispute. Matching votes can trigger an audit. Otherwise the procedure records an automatic approval. An error rolls back the operation and its audit events.

The application checks the last active manager during account and membership changes. The correction endpoint also rejects requests from a former annotator of that image. Direct SQL callers of the reopening procedure do not receive that API check. The resolution trigger independently prevents self-review. Keep workflow credentials inside the API.

## Task division

| Member | Responsibility | Evidence to present |
| --- | --- | --- |
| Đặng Tuấn Minh | Project coordination, data preparation and import, integration checks, documentation and demo | [Data workflow](../data/README.md), [release checks](../database/demo_checks.sql), [project report](paper/report.pdf) |
| Nguyễn Quý Tú | Relational design, MySQL DDL, constraints and release integrity | [ERD](erd-and-relational-schema.md), [schema](../database/schema.sql), [release tests](../tests/test_releases.py) |
| Ngô Văn Thắng | FastAPI, authorization, service accounts and API tests | [API setup](../backend/README.md), [API tests](../tests/test_api.py) |
| Nguyễn Đình Nam Khánh | React interface, role-based workflows and frontend tests | [Workspace](../frontend/README.md), [frontend tests](../frontend/tests/api.test.ts) |

These responsibilities describe the team's division of work. Several features span more than one member's area.

## Scope and trust boundaries

The unit of work is one image in one dataset. A vote is evidence from one assignment. An approval is a decision at a point in time. A version item is the decision a manager actually released. Bounding boxes and multiple labels per image fall outside this model.

| Boundary | Responsibility | Failure to guard against |
| --- | --- | --- |
| React → [FastAPI](../backend/main.py) | Resolve the authenticated user and scope reads to the project and assignment. Keep drafts client-side until submission. | A hidden button alone cannot prevent access to a peer vote. Check authorization on the server. |
| API → [workflow procedures](workflow.md) | Pass the authenticated actor on an idle connection. The procedure locks the image and owns commit or rollback. | An exception after the first write must leave neither a partial decision nor a misleading audit event. |
| Manager → [publisher](../backend/releases.py) | Start one repeatable-read transaction, allocate a header, select eligible revisions, write items and seal the release. | A failed CSV conversion must roll back the header and all items. |
| [Reporting](../backend/reporting.py) → views | Read current progress and historical events separately. Scope each result to the requested project. | Counting corrections as new work inflates throughput. An open correction can reduce current approvals without erasing past events. |

Project roles belong to users within a project. MySQL service accounts belong to the backend. The workflow account executes the six public workflow procedures. The publisher needs only the account ID and active flag from AppUser. The [grant capture](verification/grants-integrated.txt) predates that restriction. The [fresh publisher test](verification/final-checks.md#publisher-scope) confirms both allowed columns and four denials. Recheck older installations independently.

## How an image changes state

[ImageWorkflow](../database/schema.sql) derives status at read time. Evaluate the rows below from top to bottom and stop at the first match. This precedence lets a correction temporarily hide an older approval without deleting it.

| Condition | State | Next action |
| --- | --- | --- |
| An open case exists | IN_REVIEW | An independent reviewer records a label and reason. |
| At least one revision exists | APPROVED | A manager may publish an eligible image. A reviewer may reopen it. |
| No live assignments | UNASSIGNED | Assign a pair. |
| One live assignment | VACANT | Fill the free slot. The remaining vote, if any, survives. |
| Two live slots with one vote | IN_PROGRESS | Wait for the other submission. |
| Remaining normal case, two live slots without votes | ASSIGNED | Either annotator may submit first. |

A completed pair routes inside the second submission transaction. Matching labels enter review when sampled for audit. Otherwise a match creates an automatic revision. A mismatch opens a dispute. References can reach APPROVED and still be ineligible for publication.

## Publication and recovery

1. The publisher calls `sp_begin_version` inside its own transaction. A lock on the active dataset serializes version allocation. The procedure checks manager membership and inserts an unsealed header.
2. The publisher reads the latest revision for each eligible image. It requires two completed live assignments, no reference answer and no open review. A composite foreign key prevents a revision from another image satisfying the reference.
3. The publisher freezes label text in VersionItem. It sorts by image number, quotes labels, encodes UTF-8 with LF line endings and stores a SHA-256 digest with the publication time. PublishedDecision exposes only sealed versions.
4. On failure the transaction rolls back. On export the backend recalculates the digest. A mismatch warrants investigation before distributing the CSV. Follow the [independent release checks](reproduce.md#verify-a-release).

In the Reviewed fixture, image 2 changed revision, image 4 had an open correction and image 400 became eligible. One addition offsets one removal. Both versions therefore contain 323 rows, although three images differ.

## Physical design and trade-offs

- **Live slots.** The generated `live_marker` is null for cancelled attempts. Unique indexes constrain both slot and annotator among live rows while retaining cancelled attempts. A replacement receives its own assignment ID.
- **Review queue.** The index starts with dataset and open status. Within those equality filters it orders by opening time, image number and case number. In [run 2](../benchmark/final/README.md), the first 50 rows took 0.335 ms versus 1.705 ms with the original index. The joined query lost to the no-index baseline in [run 1](../benchmark/README.md). Measure the full query before generalizing.
- **Historical facts.** A label rename affects the catalog. It must leave the released spelling intact. A revision preserves the decision and a version item preserves the exported text. See the [dependency analysis](erd-and-relational-schema.md#5-normalization-through-3nf).
- **Retention.** Foreign keys and append-only triggers protect history. Archive referenced catalog entries. The [recorded partitioning experiment](verification/final-checks.md) failed with MySQL error 1506, so the schema retains its foreign keys and uses indexes.

## From requirements to acceptance checks

Each row identifies a representative check. The [test plan](verification/test-plan.md) distinguishes automated coverage from manual inspection. The [recorded run](verification/final-checks.md) applies to its stated revision only.

| ID | Behavior and implementation | How to verify |
| --- | --- | --- |
| FR01 | Account status and ProjectMember control access. | A01 and A02 check revocation and protection of the final active manager. |
| FR02 | The catalog scopes changes by project and tracks active records. | Check `test_search_and_sort` and A05. Manually delete an unused label and try the same with a referenced one. |
| FR03 | Distinct live assignments retain cancellation history. | D02 and `test_reassignment_and_dispute` check that a cancelled assignment cannot submit. |
| FR04 | Assignment ownership and the Annotation key limit a user to one vote. | Run `test_ownership_and_composite_keys`. Inspect the annotator response for absence of the other vote. |
| FR05 | The second submission routes the pair under one lock. | D01 checks a single revision. `test_forced_audit` sends matching votes to review. |
| FR06 | The resolution trigger checks independence and the open case. | D03 checks competing decisions. The December 28 run includes 20 trials. |
| FR07 | ReferenceItem stores the hidden answer. | Run `test_reference_and_replacement`. Check 40 references, 363 approvals and zero leaked rows in both Reviewed releases. |
| FR08 | Reopening creates a case and resolution appends a revision. | A04 checks self-reopening. `test_dispute_correction_and_frozen_csv` checks history. |
| FR09 | DatasetVersion and VersionItem freeze each release. | D04–D06 check numbering, rollback and re-export. Compare the three differences independently in SQL. |
| FR10 | Current work comes from ImageWorkflow. DailyProjectApproval counts historical events excluding reference tasks. | A06 checks trends and attribution. Reconcile daily, monthly and annual arrays for both [history projects](../data/README.md#reproduce-36-months-of-analytics). |

## Decisions following [peer review](https://github.com/Datumi07/DatabaseProject-LabelForge/issues/1)

1. **Unfinished work.** A manager can replace a pending assignment under the image lock. The cancelled row retains its identity and history. Test both reassignment and a submission racing cancellation in [test_releases.py](../tests/test_releases.py).
2. **Local identifiers.** BR06 ties a revision to a review using dataset, image and case together. BR07 ties an item to its version and its exact image revision. Repeated image numbers across datasets cannot link unrelated decisions. See [the foreign key map](erd-and-relational-schema.md#foreign-key-map).
3. **Version comparisons.** Show additions, removals and changes with old and new revisions, label text and decision sources. The [SQL checks](../database/demo_checks.sql) demonstrate why equal release sizes alone do not establish equal content.
