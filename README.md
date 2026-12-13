# Database Project COMP 3030/ LabelForge

**Collaborative Image Annotation, Quality Control and Dataset Versioning**

**VinUniversity · COMP3030 Databases and Database Systems · Fall 2026**  
Milestone 1 · Project Proposal

## Brief Description

Two annotators label the same traffic sign as “No parking.” A reviewer later discovers that the correct label is “No stopping.” Which dataset release contains the error? Who corrected it, and can the team reproduce the original export?

LabelForge will help computer vision teams manage independent labeling, resolve disagreements, audit matching submissions and publish versioned datasets. MySQL will preserve each original submission and every approval decision so a correction can appear in a new release without changing an earlier one.

The first release will support **single-label image classification**. Model training, automatic prediction and bounding-box editing are outside the project scope.

## Functional and Non-Functional Requirements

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
- **Performance** — Compare review queue latency and rows examined before and after adding a composite index on project, status and creation time. Use EXPLAIN ANALYZE on the same seeded workload.
- **Portability** — Provide a Docker Compose setup, schema scripts, sample records and documented tests. Keep credentials and private datasets out of Git.

## Planned Core Entities

The team will produce an MDM Crow’s Foot ERD, a relational schema with primary and foreign keys, a data dictionary and a normalization analysis through 3NF.

| Area | Core entities | Relationships and constraints |
| --- | --- | --- |
| Access | User, Project, ProjectMember | Membership links users to projects and records their roles. |
| Catalog | Dataset, Image, Label | A project owns datasets and a label vocabulary. Each image belongs to one dataset. |
| Work allocation | Assignment, Annotation | Each image has two assignment slots. Unique image–user and image–slot pairs prevent duplicate allocation. Each annotation references one unique assignment. |
| Quality control | ReferenceItem, ReviewCase, LabelRevision | Reference items store verified answers. Review cases distinguish disputes, audits and corrections. Each approved revision records its origin. |
| Publication | DatasetVersion, VersionItem | Version numbers are unique within a dataset. Each version contains at most one item per image and points to a specific approved revision. |
| Traceability | AuditLog | Records the actor, action, affected record and timestamp for status and permission changes. |

### MySQL Implementation Plan

- **Stored procedures** — sp_assign_pair, sp_submit_annotation, sp_resolve_review and sp_publish_version will enforce the workflow.
- **Transactions** — Lock the image before comparing submissions, lock the open case before resolving it and publish each release from a consistent snapshot. Roll back incomplete operations.
- **Constraints and triggers** — Enforce valid references and unique submissions. Record status transitions in the audit log and protect published items from edits.
- **Views and window functions** — Summarize daily, monthly and annual progress and rank frequently confused label pairs within each project.

## Tech Stack

| Component | Technology |
| --- | --- |
| Database | MySQL 8.0 with InnoDB |
| Backend | Python, FastAPI, MySQL Connector/Python |
| Frontend | React, TypeScript, Recharts |
| Image storage | Local volume with image paths and checksums in MySQL |
| Testing and deployment | Pytest, Docker Compose, GitHub |

## Team Members and Roles

- Đặng Tuấn Minh
- Nguyễn Quý Tú
- Ngô Văn Thắng
- Nguyễn Đình Nam Khánh

Individual roles will be agreed upon once the project schedule is confirmed.

## Project Timeline

The following three-week plan is provisional. The team will adjust it to the confirmed course schedule.

| Period | Planned activities | Milestone |
| --- | --- | --- |
| Registration · 13 December 2026 | Select the topic, register the team and publish the proposal on GitHub. | Public repository and README |
| Week 1 | Define business rules, model relationships using MDM Crow’s Foot notation, normalize the schema to 3NF and prepare sample data. | ERD, data dictionary and working MySQL schema |
| Week 2 | Implement project access, task assignment, independent submissions and review decisions. Test duplicate and simultaneous submissions. | Working annotation and review workflow |
| Week 3 | Integrate quality audits, reference tasks, versioned CSV exports and reports. Benchmark the review queue and test release reproducibility. | Tested application, documentation and live demo |

**Demo goal.** Publish V1, correct a shared labeling error and publish V2. Show that the comparison identifies the corrected image and that exporting V1 again produces the original CSV checksum.
