# Database Project COMP 3030/ LabelForge

**Collaborative Image Annotation, Quality Control and Dataset Versioning**

**VinUniversity · COMP3030 Databases and Database Systems · Fall 2026**  
Milestone 1 · Project Proposal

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
| FR03 | Project manager | Register images, assign each to two distinct project annotators and filter work by dataset, assignee or status. |
| FR04 | Annotator | View assigned images and submit one valid project label per assignment without seeing the other submission. |
| FR05 | System | Compare both submissions. Route disagreements and a configurable random sample of agreements to review. Approve other agreements automatically. |
| FR06 | Reviewer | Inspect both submissions, choose a valid final label and record a reason. Reviewers cannot decide cases they annotated. |
| FR07 | Project manager | Maintain hidden reference images with verified labels and assess annotator reliability on those images. Exclude reference tasks from releases. |
| FR08 | Reviewer | Reopen a suspected error and append a corrected decision with a reason. Preserve earlier decisions and original submissions. |
| FR09 | Project manager | Publish a numbered release, compare two releases and download any published version as CSV with one row per approved image. |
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

## Planned Core Entities

The preliminary model has **14 entities**. The three Crow’s Foot diagrams below share the same tables wherever a name repeats. The design document will include the consolidated MDM Crow’s Foot ERD, 3NF analysis and MySQL DDL.

**Key** — PK = primary key, FK = foreign key, UK = unique key. Multiple PK fields form one composite key. Solid lines indicate identifying relationships. Dashed lines indicate non-identifying relationships.

### 1. Accounts, project access and image catalog

```mermaid
erDiagram
    User ||--o{ ProjectMember : joins
    Project ||--o{ ProjectMember : includes
    Project ||..o{ Dataset : contains
    Project ||..o{ Label : defines
    Dataset ||..o{ Image : contains
    User {
        bigint user_id PK
        varchar email UK
        varchar password_hash
        boolean is_admin
        boolean is_active
    }
    Project {
        bigint project_id PK
        varchar name
        decimal audit_rate
        varchar status
    }
    ProjectMember {
        bigint project_id PK, FK
        bigint user_id PK, FK
        varchar project_role
    }
    Dataset {
        bigint dataset_id PK
        bigint project_id FK
        varchar name
        varchar status
    }
    Label {
        bigint label_id PK
        bigint project_id FK
        varchar label_name
        boolean is_active
    }
    Image {
        bigint image_id PK
        bigint dataset_id FK
        varchar file_path
        char file_sha256
        varchar status
    }
```

A user can join several projects. We propose one role per membership and a separate administrator flag for account management. Label names must be unique within each project. A referenced label can be retired while its history remains available.

### 2. Independent submissions and quality review

```mermaid
erDiagram
    Image ||..o{ Assignment : receives
    User ||..o{ Assignment : annotates
    Assignment ||--o| Annotation : produces
    Label ||..o{ Annotation : classifies
    Image ||--o| ReferenceItem : has
    Label ||..o{ ReferenceItem : verifies
    Image ||..o{ ReviewCase : requires
    User |o..o{ ReviewCase : resolves
    Assignment {
        bigint assignment_id PK
        bigint image_id FK
        bigint annotator_id FK
        tinyint slot_no
        datetime assigned_at
    }
    Annotation {
        bigint assignment_id PK, FK
        bigint label_id FK
        datetime submitted_at
    }
    ReferenceItem {
        bigint image_id PK, FK
        bigint verified_label_id FK
    }
    ReviewCase {
        bigint case_id PK
        bigint image_id FK
        bigint reviewer_id FK "nullable until claimed"
        varchar case_type
        varchar status
        datetime created_at
        datetime resolved_at
        text reason
    }
```

Both `annotator_id` and `reviewer_id` refer to `User.user_id`. A reference item stores the verified answer separately from the submitted labels. The application will hide the answer from annotators and report reference accuracy separately from agreement.

### 3. Decisions, published versions and audit history

```mermaid
erDiagram
    Image ||..o{ LabelRevision : tracks
    Label ||..o{ LabelRevision : specifies
    ReviewCase |o..o| LabelRevision : produces
    Dataset ||..o{ DatasetVersion : releases
    User ||..o{ DatasetVersion : publishes
    DatasetVersion ||--o{ VersionItem : includes
    Image ||--o{ VersionItem : appears_in
    LabelRevision ||..o{ VersionItem : supplies
    User |o..o{ AuditLog : acts
    LabelRevision {
        bigint revision_id PK
        bigint image_id FK
        bigint label_id FK
        bigint case_id FK, UK "null for automatic approval"
        int revision_no
        datetime approved_at
    }
    DatasetVersion {
        bigint version_id PK
        bigint dataset_id FK
        bigint published_by FK
        int version_no
        datetime published_at
        char csv_sha256
    }
    VersionItem {
        bigint version_id PK, FK
        bigint image_id PK, FK
        bigint revision_id FK
        varchar exported_label
        char image_sha256
    }
    AuditLog {
        bigint log_id PK
        bigint actor_id FK "null for system actions"
        varchar action
        varchar entity_type
        bigint entity_id
        datetime occurred_at
    }
```

`published_by` and `actor_id` reference `User.user_id`. The audit target is recorded as an entity type and identifier. The latest revision number identifies the current decision for an image. A release always references a specific revision.

| Release | Image | Revision | Exported label |
| --- | --- | --- | --- |
| V1 | 42 | 1 · automatic approval | No parking |
| V2 | 42 | 2 · reviewer correction | No stopping |

To reproduce V1, the exporter reads the frozen text from its version items in image ID order using a fixed CSV format. A subsequent edit to the label catalog cannot change that file.

## Business Rules and Database Enforcement

These are proposed project rules. The ERD shows cardinalities, while the constraints and procedures below cover limits and conditions that the diagram cannot express.

| Rule | Expected behavior | Planned enforcement |
| --- | --- | --- |
| BR01 · Access | Only active members with the required project role can perform a task. | Resolve the project through Image → Dataset and check ProjectMember before each operation. |
| BR02 · Pairing | An image starts unassigned and receives exactly two distinct annotators together. | Restrict slot numbers to 1 and 2. Make both (image_id, slot_no) and (image_id, annotator_id) unique. Insert both rows atomically. |
| BR03 · Submission | An annotator submits once, using an active label from the same project. | Use assignment_id as the Annotation PK. Check ownership and label scope before insertion. |
| BR04 · Routing | The second submission creates one outcome. Disagreements require review. Agreements are sampled at the project audit rate or approved automatically. | Lock the image before reading submissions. Record the routing decision in the same transaction. |
| BR05 · Review | Only one case may be open per image. Neither original annotator may resolve it. | Serialize case creation on the image row. Check reviewer eligibility and require a reason before closing the case. |
| BR06 · Correction | Keep original submissions and append each new approval. | Enforce unique (image_id, revision_no) and at most one revision per review case. Verify that the case belongs to the image. |
| BR07 · Publication | Exclude reference tasks, unfinished images and open cases. Each eligible image appears once per release. | Use a consistent snapshot, unique (dataset_id, version_no) and the VersionItem composite PK. Validate revision ownership and dataset membership. |
| BR08 · History | A published release stays reproducible. | Restrict updates and deletes on released rows and compare the regenerated CSV checksum with csv_sha256. |

### MySQL Implementation Plan

| Object | Responsibility |
| --- | --- |
| `sp_assign_pair` | Validate both annotators and create the assignment pair or roll back both inserts. |
| `sp_submit_annotation` | Save the submission, compare the pair and create a review case or automatic revision. |
| `sp_resolve_review` | Lock the pending case, append the approved revision and close the case together. |
| `sp_publish_version` | Allocate a version number and capture eligible revisions in a single transaction. |
| Audit triggers | Record image status transitions and project role changes in AuditLog. |
| Reporting views | Track completion, review backlog and initial agreement by project and period. Use window functions to rank frequently disputed label pairs. |
| Candidate indexes | Compare review queue plans using ReviewCase(status, created_at, image_id), Image(dataset_id, status) and Dataset(project_id). |

**Validation plan.** Use two simultaneous submissions to verify that only one outcome is recorded. Reject duplicate submissions, cross-project labels and self-review. Compare the review queue using the same seeded data before and after indexing.

## Tech Stack

| Component | Technology |
| --- | --- |
| Database | MySQL 8.0 with InnoDB |
| Backend | Python, FastAPI, MySQL Connector/Python |
| Frontend | React, TypeScript, Recharts |
| Image storage | Local volume with image paths and checksums in MySQL |
| Testing and deployment | Pytest, Docker Compose, GitHub |

## Planned Repository Structure

The following layout describes the intended implementation. Directories will be added as their contents are developed.

| Path | Contents |
| --- | --- |
| `README.md` | Proposal, scope and milestones |
| `docs/` | ERD, relational mapping, data dictionary, task division and final report |
| `database/` | MySQL schema, constraints, indexes, procedures, triggers, views and seed scripts |
| `backend/` | FastAPI routes, access checks, database connections and CSV export |
| `frontend/` | React workspaces for annotation, review and reporting |
| `tests/` | Pytest fixtures, concurrency tests, release checks and query benchmarks |
| `compose.yaml` | Local services and persistent volumes for MySQL and image files |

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
