# LabelForge database design

VinUniversity · COMP3030 · Fall 2026

An image can have two matching submissions and still be wrong. LabelForge stores what people submitted, what the team approved and what each release contained as separate facts. The application supports one classification label per image.

## Design documents

| Component | Source | What to inspect |
| --- | --- | --- |
| Entity relationships | [Crow’s Foot ERD](erd-and-relational-schema.md#1-entity-relationships) | Participation, optional decisions and identifying relationships |
| Relational model | [Table definitions](erd-and-relational-schema.md#2-relational-schemas) | Primary keys, foreign keys, unique constraints and local counters |
| Normalization | [Functional dependencies and 3NF](erd-and-relational-schema.md#5-normalization-through-3nf) | Determinants and the distinction between current and historical values |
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
| Đặng Tuấn Minh | Project coordination, data preparation and import, integration checks, documentation and demo | [Data workflow](../data/README.md), [release checks](../database/demo_checks.sql), [project report](report.md) |
| Nguyễn Quý Tú | Relational design, MySQL DDL, constraints and release integrity | [ERD](erd-and-relational-schema.md), [schema](../database/schema.sql), [release tests](../tests/test_releases.py) |
| Ngô Văn Thắng | FastAPI, authorization, service accounts and API tests | [API setup](../backend/README.md), [API tests](../tests/test_api.py) |
| Nguyễn Đình Nam Khánh | React interface, role-based workflows and frontend tests | [Workspace](../frontend/README.md), [frontend tests](../frontend/tests/api.test.ts) |

These responsibilities describe the team's division of work. Several features span more than one member's area.

## From requirements to acceptance checks

| Requirements | Where the design stores the facts | What to check |
| --- | --- | --- |
| FR01–02 | AppUser, ProjectMember, Project, Dataset, Label and AuditLog | Revocation blocks further access. Removing the last active manager fails. Referenced catalog rows survive. |
| FR03–04 | Image, Assignment and Annotation | Two different people occupy the live slots. A replacement preserves the cancelled record. A submitted slot cannot be reassigned. |
| FR05–06 | ReviewCase and LabelRevision | Concurrent votes produce one outcome. Forced audit sends matching votes to review. A participant cannot decide their own case. |
| FR07 | ReferenceItem | Annotators cannot see the verified answer. A reviewed demo exports 323 ordinary approvals and zero references per version. |
| FR08–09 | LabelRevision, DatasetVersion and VersionItem | A correction adds history. Fetching V1 after publishing V2 returns byte-identical content. |
| FR10 | Dataset, ImageWorkflow and dated LabelRevision rows | Exclude reference items. Group first approvals and corrections separately. Compare both projects with the [three-year fixture](../data/README.md#reproduce-36-months-of-analytics). |

## Decisions following [peer review](https://github.com/Datumi07/DatabaseProject-LabelForge/issues/1)

1. **Unfinished work.** A manager can replace a pending assignment under the image lock. The cancelled row retains its identity and history. Test both reassignment and a submission racing cancellation in [test_releases.py](../tests/test_releases.py).
2. **Local identifiers.** BR06 ties a revision to a review using dataset, image and case together. BR07 ties an item to its version and its exact image revision. Repeated image numbers across datasets cannot link unrelated decisions. See [the foreign key map](erd-and-relational-schema.md#foreign-key-map).
3. **Version comparisons.** Show additions, removals and changes with old and new revisions, label text and decision sources. The [SQL checks](../database/demo_checks.sql) demonstrate why equal release sizes alone do not establish equal content.
