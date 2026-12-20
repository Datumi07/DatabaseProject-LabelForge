# Database Project COMP 3030/ LabelForge

**Collaborative Image Annotation, Quality Control and Dataset Versioning**

**VinUniversity · COMP3030 Databases and Database Systems · Fall 2026**  
Database design and implementation

## Brief Description

Two annotators label the same traffic sign as “No parking.” A reviewer later discovers that the correct label is “No stopping.” Which dataset release contains the error? Who corrected it, and can the team reproduce the original export?

LabelForge will help computer vision teams manage independent labeling, resolve disagreements, audit matching submissions and publish versioned datasets. MySQL will preserve each original submission and every approval decision so a correction can appear in a new release without changing an earlier one.

The first release will support **single-label image classification**. Model training, automatic prediction and bounding-box editing are outside the project scope.

## Functional and Non-Functional Requirements

### User Roles

| Role | Scope |
| --- | --- |
| Administrator | Manage accounts, permissions and audit history across the system. |
| Project manager | Manage datasets, labels, assignments, quality checks and releases within a project. |
| Annotator | Label assigned images independently and track personal progress. |
| Reviewer | Resolve disputes, audit agreements and document corrections. |

### Functional Requirements

| ID | Role | Required behavior |
| --- | --- | --- |
| FR01 | Administrator | Manage accounts, deactivate users, grant project roles and inspect the audit trail. |
| FR02 | Project manager | Create, view, edit and archive projects, datasets and labels. Delete unused records and preserve referenced ones. |
| FR03 | Project manager | Register images, assign two distinct annotators, cancel or reassign pending work with history, and filter by dataset, assignee or status. |
| FR04 | Annotator | View assigned images and submit one valid project label per assignment without seeing the other submission. |
| FR05 | System | Compare both submissions. Route disagreements and a configurable random sample of agreements to review. Approve other agreements automatically. |
| FR06 | Reviewer | Inspect both submissions, choose a valid final label and record a reason. Reviewers cannot decide cases they annotated. |
| FR07 | Project manager | Maintain hidden reference images with verified labels and assess annotator reliability on those images. Exclude reference tasks from releases. |
| FR08 | Reviewer | Reopen a suspected error and append a corrected decision with a reason. Preserve earlier decisions and original submissions. |
| FR09 | Project manager | Publish a numbered release, compare revisions, labels and decision sources, and download any published version as CSV with one row per approved image. |
| FR10 | Project manager | Monitor completion, review backlog, agreement, audit corrections and frequently confused label pairs by project and period. |

### Annotation Workflow

```mermaid
flowchart TD
    A[Assign two annotators] --> B[Collect independent submissions]
    B --> C{Labels match?}
    C -->|No| D[Dispute review]
    C -->|Yes| E{Selected for audit?}
    E -->|Yes| F[Quality audit]
    E -->|No| G[Automatic approval]
    D --> H[Reviewer decision with reason]
    F --> H
    H --> I[Approved label revision]
    G --> I
    I --> J[Publish dataset version]
    I --> K[Reopen for correction]
    K --> H
```

- An image awaiting a second submission, review or correction is excluded from new releases.
- The second submission must produce exactly one outcome, even if both annotators submit simultaneously.
- A published version fixes the image identifier, checksum, approved revision and exported label text. Later edits cannot change past CSV exports.
- Agreement alone cannot establish accuracy. Random audits help detect shared errors.

### Non-Functional Requirements

- **Integrity** — Concurrent submissions must never create duplicate reviews or conflicting current approvals.
- **Access control** — Check project membership and role on every restricted operation. Use password hashing, parameterized queries and least-privilege database accounts.
- **Reproducibility** — Re-exporting a published version must produce the same ordered CSV and checksum after later corrections.
- **Performance** — Compare review queue latency and rows examined before and after adding the candidate review queue indexes. Use EXPLAIN ANALYZE on the same seeded workload.
- **Portability** — Provide a Docker Compose setup, schema scripts, sample records and documented tests. Keep credentials and private datasets out of Git.

## Database design

The [relational schema](docs/erd-and-relational-schema.md) defines the 14 tables, their keys, participation rules and 3NF analysis. The [MySQL DDL](database/schema.sql) creates the tables, checks, indexes, triggers, label validator, `sp_begin_version` procedure and `PublishedDecision` view.

```mermaid
erDiagram
    AppUser ||--o{ ProjectMember : holds
    Project ||--o{ ProjectMember : admits
    Project ||..o{ Dataset : contains
    Project ||..o{ Label : defines
    Dataset ||--o{ Image : contains
    Image ||..o{ Assignment : receives
    AppUser ||..o{ Assignment : annotates
    AppUser ||..o{ Assignment : assigns
    AppUser |o..o{ Assignment : cancels
    Assignment ||--o| Annotation : yields
    Label ||..o{ Annotation : classifies
    Image ||--o| ReferenceItem : has
    Label ||..o{ ReferenceItem : verifies
    Image ||--o{ ReviewCase : undergoes
    AppUser |o..o{ ReviewCase : resolves
    Image ||--o{ LabelRevision : accumulates
    Label ||..o{ LabelRevision : specifies
    ReviewCase |o..o| LabelRevision : produces
    Dataset ||--o{ DatasetVersion : publishes
    AppUser ||..o{ DatasetVersion : publishes
    DatasetVersion ||--o{ VersionItem : includes
    LabelRevision ||..o{ VersionItem : supplies
    AppUser |o..o{ AuditLog : performs
```

A solid line identifies a child by its parent's key. A dashed line connects a child whose primary key omits part or all of the parent key. The circle marks optional participation and the fork means many.

| Relation | Primary key | Integrity rule |
| --- | --- | --- |
| AppUser | `user_id` | Email is unique. |
| Project | `project_id` | Audit rate is between zero and one. |
| ProjectMember | `project_id, user_id` | One role per user in a project. |
| Dataset | `dataset_id` | Its project is fixed. |
| Label | `label_id` | Names are unique within a project. |
| Image | `dataset_id, image_no` | The file digest is immutable. |
| Assignment | `assignment_id` | A live slot has one assignee. The same person cannot occupy both slots. |
| Annotation | `assignment_id` | One original submission per assignment. |
| ReferenceItem | `dataset_id, image_no` | A verified answer excludes the image from releases. |
| ReviewCase | `dataset_id, image_no, case_no` | At most one case can be open per image. |
| LabelRevision | `dataset_id, image_no, revision_no` | Each reviewed revision references one resolved case on that image. |
| DatasetVersion | `dataset_id, version_no` | Publication seals the header with a timestamp and CSV checksum. |
| VersionItem | `dataset_id, version_no, image_no` | The version and revision must belong to the same dataset and the revision must belong to this image. |
| AuditLog | `log_id` | Events retain the actor and historical target key. |

### Assignment history and local IDs

Cancellation records who cancelled a pending assignment, when and why. A replacement gets a new assignment ID in the vacant slot. The original row remains available for audit. Triggers reject cancellation after submission and enforce active, same-project labels on annotations, verified answers and approvals.

Omit `image_no`, `case_no`, `revision_no` or `version_no` when inserting the row that defines it. Insert triggers increment a persistent counter on the owning dataset or image under a row lock. Deleting an unused image leaves its number spent. A rolled-back insert never issues a public ID. Read the counter inside the transaction and expose the ID only after commit. [Allocation protocol](docs/erd-and-relational-schema.md#local-number-allocation)

### Publication, export and comparison

[backend/releases.py](backend/releases.py) accepts an idle MySQL Connector/Python connection and the authenticated manager's user ID. Each call owns one transaction. The publisher selects the latest approved revisions with two completed assignments, excluding reference images and open cases. It reads one consistent snapshot, stores the label text, hashes the CSV bytes and seals the version before commit.

```python
from backend.releases import compare_versions, export_version, publish_version

version = publish_version(connection, dataset_id=7, actor_id=1)
csv_bytes = export_version(connection, dataset_id=7, version_no=version, actor_id=1)
changes = compare_versions(connection, dataset_id=7, before=1, after=2, actor_id=1)
```

The comparison example assumes versions 1 and 2 exist. Results are ordered by image number. Each `ADDED`, `REMOVED` or `CHANGED` result includes the available before and after decisions. A decision contains the revision, exported label and source (`AUTOMATIC`, `DISPUTE`, `AUDIT` or `CORRECTION`). A missing side is `None`.

| Dataset | Image | Release | Revision | Label | Decision source |
| --- | --- | --- | --- | --- | --- |
| 7 | 42 | V1 | 1 | No parking | AUTOMATIC |
| 7 | 42 | V2 | 2 | No stopping | CORRECTION |

The CSV header is `dataset_id,image_no,image_sha256,revision_no,label`. The serializer sorts numerically by image number, writes UTF-8 without a BOM, terminates every record with LF and always quotes the label, doubling internal quotes. Image digests use lowercase hex. The backend stores the SHA-256 of the complete byte sequence as 32 bytes and verifies it before returning a download. [Full CSV contract](docs/erd-and-relational-schema.md#4-corrections-and-publication-across-tables)

## Run the release tests

The [release tests](tests/test_releases.py) use synthetic records and image checksums. You can run the entire suite without downloading traffic sign photos. For the optional demo dataset, see the [data notes](data/README.md).

| Function in [backend/releases.py](backend/releases.py) | What the tests check |
| --- | --- |
| `serialize_csv()` | Exact output bytes for empty releases, numeric ordering, Vietnamese text, quotes and line breaks |
| `publish_version()` | Manager access, concurrent version allocation, exclusion of open corrections and rollback after failure |
| `export_version()` | Reproducing an earlier release after a correction and detecting a checksum mismatch |
| `compare_versions()` | Added, removed and changed images, including decision sources and label renames |

### CSV test

From the repository root, run the following command with Python 3.10+. With `LF_TEST_HOST` unset, one CSV test runs using the standard library and ten MySQL tests are skipped.

```powershell
python -m unittest discover -s tests -v
```

### Full suite

Use MySQL 8.0.30+ with InnoDB and strict SQL mode. Set `LF_TEST_PASSWORD` through the environment and adjust the connection settings below. The test account needs permission to create and drop a randomly named `lf_test_*` database, install the schema and run the tests. The suite loads [schema.sql](database/schema.sql), creates sample records, and drops its temporary database on completion.

```powershell
python -m pip install mysql-connector-python==9.4.0
$env:LF_TEST_HOST = "127.0.0.1"
$env:LF_TEST_PORT = "3306"
$env:LF_TEST_USER = "labelforge_test"
python -m unittest discover -s tests -v
```

The integration tests also exercise database constraints directly, including cross-project label rejection, assignment cancellation and protection against image number reuse.

## Set up a local project database

For a persistent database, open the MySQL client from the repository root and load the schema once into an empty database.

```sql
CREATE DATABASE labelforge CHARACTER SET utf8mb4;
USE labelforge;
SOURCE database/schema.sql
```

## Tech stack

| Component | Technology |
| --- | --- |
| Database | MySQL with InnoDB |
| Backend | Python, MySQL Connector/Python, planned FastAPI routes |
| Frontend | React, TypeScript, Recharts |
| Image storage | Local volume with image paths and checksums in MySQL |
| Testing and deployment | Python unittest, GitHub, planned Docker Compose setup |

## Implementation status

The repository includes the database schema, Python release functions and [tests](tests/test_releases.py). The [workflow procedures](docs/workflow.md) handle assignment, routing, review and audit events. Remaining work includes reporting views, FastAPI routes, React workspaces and Docker Compose setup. The [business rule matrix](docs/erd-and-relational-schema.md#3-business-rules-and-enforcement) describes the complete workflow design.

## Team Members and Roles

- Đặng Tuấn Minh
- Nguyễn Quý Tú
- Ngô Văn Thắng
- Nguyễn Đình Nam Khánh

The team will document individual responsibilities in the design document due on 25 December 2026.

## Project Timeline & Deadlines

| Dates (2026) | Activity or deliverable |
| --- | --- |
| 7–13 December | Register the team, select the project topic and publish the proposal on GitHub. |
| 14–18 December | Review other teams’ proposals and provide peer feedback. |
| 19–27 December | Design and implement the database, test the annotation and review workflows, and prepare the final submission and presentation. |
| **25 December** | **Design document due** — include the ERD, SQL data definition language (DDL) statements and division of tasks. |
| **27 December** | **Final submission and presentation slides due.** |
| **28 December** | **Final presentation and Q&A.** |

**Demo goal.** Publish V1, correct a shared labeling error and publish V2. Show that the comparison identifies the corrected image and that exporting V1 again produces the original CSV checksum.

## Local demo

See the [PowerShell import and workflow guide](data/README.md#load-a-reviewed-demo-and-simulate-the-workflow) for a fresh demo database. The release unit tests remain independent of the photo bundle.
