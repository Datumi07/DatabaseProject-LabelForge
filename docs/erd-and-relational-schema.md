# LabelForge · ERD and relational schema

**Design target:** MySQL 8.0.30+ with InnoDB. The unit of work is one image in one dataset. Two annotators submit independently, a decision approves a label, and a release identifies the exact decision it exported. This design maps the proposal's 14 entities to 14 relations.

## 1. Entity relationships

Download the report diagram as [SVG](erd/erd.svg) or [high-resolution PNG](erd/erd.png). It shows all 14 tables and 23 foreign keys. Section 2 lists the attributes and composite keys.

Read each end of a line beside its entity. `||` means exactly one, `o|` (or `|o` on the left) means zero or one, and `o{` means zero or many. A minimum of one indicates mandatory participation. A solid line means the child's primary key includes the full parent key. A dashed line denotes a non-identifying relationship.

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

**Participation over time.** A newly registered image has zero assignments. Initial assignment creates two occupied slots together. Over its lifetime an image can have many assignment rows, with at most one uncancelled assignee per slot. Cancelling without replacement leaves a vacancy. A submitted assignment stays in its slot. An open case has zero revisions, a resolved case has exactly one, and an automatic approval has no case. A version item reaches exactly one image through its mandatory revision FK. A version with zero eligible images is allowed and exports a header-only CSV.

## 2. Relational schemas

The [executable DDL](../database/schema.sql) implements the physical schema. The boxes below give the columns in each relation. Repeated entities at the edges connect the panels. Multiple `PK` fields form one composite primary key in the order shown. The FK map gives the exact grouping for composite references. `UK` in a field comment names a composite unique constraint.

| Diagram type | MySQL declaration |
| --- | --- |
| `id`, `seq`, `slot` | `BIGINT UNSIGNED`, `INT UNSIGNED`, `TINYINT UNSIGNED`, respectively |
| `ts`, `rate`, `flag`, `digest` | UTC `DATETIME(6)`, `DECIMAL(5,4)`, `TINYINT UNSIGNED`, `BINARY(32)` for SHA-256 bytes |
| `vN`, `text` | `VARCHAR(N)`, `TEXT`, using `utf8mb4` |
| `varbinary255`, `binary16` | `VARBINARY(255)` for up to 255 bytes, `BINARY(16)` for exactly 16 bytes |
| `marker` | Virtual generated `TINYINT`, either 1 or NULL |

Every column is **NOT NULL** unless explicitly marked `NULL`. Global surrogate IDs are generated once. Image numbers are local to a dataset, case and revision numbers to an image, and version numbers to a dataset. Allocate local numbers under the owning row's lock. Once assigned, all identities and parent links are fixed. All FKs reference the full parent PK, with restrictive update and delete behavior. Archive or deactivate referenced catalog records.

### A. Accounts and catalog

```mermaid
erDiagram
    AppUser ||--o{ ProjectMember : holds
    Project ||--o{ ProjectMember : admits
    Project ||..o{ Dataset : contains
    Project ||..o{ Label : defines
    Dataset ||--o{ Image : contains
    AppUser {
        id user_id PK
        v254 email UK
        varbinary255 password_hash
        binary16 password_iv "NULL when unused"
        flag is_admin
        flag is_active
    }
    Project {
        id project_id PK
        v160 name
        rate audit_rate
        v16 status
    }
    ProjectMember {
        id project_id PK, FK
        id user_id PK, FK
        v16 project_role
    }
    Dataset {
        id dataset_id PK
        id project_id FK
        v160 name
        v16 status
        seq last_image_no
        seq last_version_no
    }
    Label {
        id label_id PK
        id project_id FK "UK label_name_in_project"
        v128 label_name "UK label_name_in_project"
        flag is_active
    }
    Image {
        id dataset_id PK, FK
        seq image_no PK
        v1024 file_path
        digest file_sha256
        seq last_case_no
        seq last_revision_no
    }
```

### B. Assignment history and review

```mermaid
erDiagram
    Image ||..o{ Assignment : receives
    Assignment ||--o| Annotation : yields
    Image ||--o| ReferenceItem : has
    Image ||--o{ ReviewCase : undergoes
    ReviewCase |o..o| LabelRevision : produces
    Image ||--o{ LabelRevision : accumulates
    Assignment {
        id assignment_id PK
        id dataset_id FK
        seq image_no FK
        slot slot_no
        id annotator_id FK
        id assigned_by FK
        ts assigned_at
        ts cancelled_at "NULL"
        id cancelled_by FK "NULL"
        v512 cancel_reason "NULL"
        marker live_marker "NULL if cancelled"
    }
    Annotation {
        id assignment_id PK, FK
        id label_id FK
        ts submitted_at
    }
    ReferenceItem {
        id dataset_id PK, FK
        seq image_no PK, FK
        id verified_label_id FK
    }
    ReviewCase {
        id dataset_id PK, FK
        seq image_no PK, FK
        seq case_no PK
        v16 case_type
        ts opened_at
        id reviewer_id FK "NULL until resolution"
        ts resolved_at "NULL"
        v512 decision_reason "NULL"
        marker open_marker "NULL if resolved"
    }
    LabelRevision {
        id dataset_id PK, FK
        seq image_no PK, FK
        seq revision_no PK
        id label_id FK
        seq case_no FK "NULL for automatic approval"
        ts approved_at
    }
```

### C. Publication and audit

```mermaid
erDiagram
    Dataset ||--o{ DatasetVersion : publishes
    AppUser ||..o{ DatasetVersion : publishes
    DatasetVersion ||--o{ VersionItem : includes
    LabelRevision ||..o{ VersionItem : supplies
    AppUser |o..o{ AuditLog : performs
    DatasetVersion {
        id dataset_id PK, FK
        seq version_no PK
        id published_by FK
        ts published_at "NULL during assembly"
        digest csv_sha256 "NULL during assembly"
    }
    VersionItem {
        id dataset_id PK, FK
        seq version_no PK, FK
        seq image_no PK, FK
        seq revision_no FK
        v128 exported_label
    }
    AuditLog {
        id log_id PK
        id actor_id FK "NULL for system action"
        v64 action
        v32 entity_type
        v128 entity_key
        text detail
        ts occurred_at
    }
```

### Credential storage

`AppUser.password_hash` is required. The API stores the Argon2id hash encrypted with MySQL `AES_ENCRYPT` (AES-256-CBC). Argon2 manages its own salt. `password_iv` holds the random 16-byte initialization vector of that row, and the key stays in `.env`, outside the database. The IV is NULL for disabled login placeholders (`!`) and test fixtures (`x`), which cannot sign in. The separate `is_active` flag controls account access.

### Queue index and derived relations

The non-unique index `ReviewCase.review_queue(dataset_id, open_marker, opened_at, image_no, case_no)` groups open cases within each dataset in the order requested by the [queue query](../database/review_queue_plan.sql). The separate unique constraint on `(dataset_id, image_no, open_marker)` enforces one open case per image.

`DailyProjectApproval(project_id, activity_date, initial_approvals, corrections)` groups `LabelRevision` rows by the owning dataset's project and the UTC date of `approved_at`. It excludes any matching `ReferenceItem` on **both** dataset and image number. Each revision 1 contributes one initial approval, including automatic and reviewed decisions. Each revision above 1 contributes one correction, even if the chosen label stays the same. A day with no eligible revisions has no row. Reopening alone contributes nothing.

### Local number allocation

| New record | Parent key to lock | Counter to read after a single insert |
| --- | --- | --- |
| Image | Dataset `(dataset_id)` | `last_image_no` |
| DatasetVersion | Dataset `(dataset_id)` | `last_version_no` |
| ReviewCase | Image `(dataset_id,image_no)` | `last_case_no` |
| LabelRevision | Image `(dataset_id,image_no)` | `last_revision_no` |

1. Begin a transaction. For workflows that check current state, lock the owner with `SELECT … FOR UPDATE` before those checks. Insert the child with the owner key and omit its new local number. Zero is the default input sentinel. Explicit nonzero values are rejected.
2. A `BEFORE INSERT` trigger increments the parent's unsigned counter. The update locks that parent through commit. The trigger copies the counter into the new PK. Allocation starts at 1 and fails at exhaustion. An update trigger blocks decreases. Keep direct counter writes and explicit global IDs out of application grants.
3. For a single insert, retrieve the assigned number from that parent's counter with a locking read on the same connection before commit. Return it to a caller only after a successful commit. A rollback cancels both writes. Numbers observed inside an aborted transaction are provisional.
4. Deletion never decrements the counter. For example, after deleting unused image 42 from dataset 7, the next image is 43 even if 41 is now the highest surviving row. Another dataset can independently issue 42. Preserve the counters when backing up or restoring data.

```sql
START TRANSACTION;
INSERT INTO Image (dataset_id, file_path, file_sha256)
VALUES (7, 'sign.png', UNHEX(SHA2('example file contents', 256)));
SELECT last_image_no FROM Dataset WHERE dataset_id = 7 FOR UPDATE;
COMMIT;
```

The example assumes dataset 7 exists. Registration supplies the digest of the actual source bytes. Global surrogate IDs use MySQL `AUTO_INCREMENT`.

### Foreign key map

Column names carry through to the parent unless the target columns are shown explicitly. Each tuple below is **one** FK. For example, both references from `VersionItem` use the very same `dataset_id` column.

| Child | Foreign keys → parent |
| --- | --- |
| ProjectMember | `project_id → Project`, `user_id → AppUser` |
| Dataset, Label | Each has `project_id → Project` |
| Image | `dataset_id → Dataset` |
| Assignment | `(dataset_id, image_no) → Image`. Each of `annotator_id`, `assigned_by`, `cancelled_by` references `AppUser(user_id)` |
| Annotation | `assignment_id → Assignment`, `label_id → Label` |
| ReferenceItem | `(dataset_id, image_no) → Image`, `verified_label_id → Label(label_id)` |
| ReviewCase | `(dataset_id, image_no) → Image`, `reviewer_id → AppUser(user_id)` |
| LabelRevision | `(dataset_id, image_no) → Image`, `label_id → Label`, **`(dataset_id, image_no, case_no) → ReviewCase`** |
| DatasetVersion | `dataset_id → Dataset`, `published_by → AppUser(user_id)` |
| VersionItem | **`(dataset_id, version_no) → DatasetVersion`**, **`(dataset_id, image_no, revision_no) → LabelRevision`** |
| AuditLog | `actor_id → AppUser(user_id)`. The pair `(entity_type, entity_key)` records the historical target, e.g. `('Image','7/42')`. It can still identify a deleted catalog row. |

### Unique and check constraints

The following checks supplement the PKs, FKs and nullability in the diagrams. InnoDB checks row-local expressions. Procedures handle counts, role membership and state in other tables. Use enforced checks on MySQL 8.0.16 or later. [MySQL CHECK constraints](https://dev.mysql.com/doc/refman/8.0/en/create-table-check-constraints.html) · [MySQL foreign keys](https://dev.mysql.com/doc/refman/8.0/en/create-table-foreign-keys.html)

| Relation | Constraint |
| --- | --- |
| AppUser, Label | `UNIQUE(email)` on AppUser and `UNIQUE(project_id, label_name)` on Label. Both use `utf8mb4_0900_as_ci` (accent-sensitive and case-insensitive). Each flag has `CHECK (flag_column IN (0,1))`. |
| Project, Dataset, ProjectMember | Each status is in `('ACTIVE','ARCHIVED')`. Project has `CHECK (audit_rate BETWEEN 0 AND 1)`. Membership role is in `('MANAGER','ANNOTATOR','REVIEWER')`. |
| Image, ReviewCase, LabelRevision, DatasetVersion | Each locally allocated number is positive in its defining table. Catalog names, label text and image paths must have positive trimmed length. |
| Assignment | `CHECK (slot_no IN (1,2))`. Either all three cancellation fields are NULL, or all are present with `cancelled_at >= assigned_at` and a nonblank reason. |
| Assignment | Use a generated index column `live_marker = CASE WHEN cancelled_at IS NULL THEN 1 ELSE NULL END`. Add `UNIQUE(dataset_id,image_no,slot_no,live_marker)` and `UNIQUE(dataset_id,image_no,annotator_id,live_marker)`. Together these allow repeated historical attempts and reject a third occupied slot or one person occupying both. |
| ReviewCase | `case_type IN ('DISPUTE','AUDIT','CORRECTION')`. Resolution fields are either all NULL or all present, with `resolved_at >= opened_at` and a nonblank reason. A generated `open_marker = CASE WHEN resolved_at IS NULL THEN 1 ELSE NULL END` and `UNIQUE(dataset_id,image_no,open_marker)` allow one open case per image. |
| LabelRevision | `UNIQUE(dataset_id,image_no,case_no)` gives each reviewed case at most one decision. A NULL case number permits the automatic decision. BR04 controls when it can be created. |
| DatasetVersion | `CHECK ((published_at IS NULL AND csv_sha256 IS NULL) OR (published_at IS NOT NULL AND csv_sha256 IS NOT NULL))`. |

The markers are physical index helpers generated from the row. MySQL permits multiple NULL entries in a unique index, so cancelled assignments and closed cases retain their original keys. [MySQL CREATE INDEX](https://dev.mysql.com/doc/refman/8.0/en/create-index.html)

## 3. Business rules and enforcement

See [workflow calls](workflow.md) for the implemented procedures. The DDL supplies constraints, integrity triggers, `require_project_label`, `sp_begin_version` and `PublishedDecision`. The [release backend](../backend/releases.py) owns publication, download and comparison transactions. Its trusted connection needs SELECT on release inputs and published data, EXECUTE on `sp_begin_version`, INSERT on VersionItem and UPDATE on the two DatasetVersion seal fields. The definer procedure checks manager access, locks the dataset, inserts the unsealed header and returns its number within the caller's transaction. Use separate accounts for schema administration and the workflow routines.

The API supplies the authenticated actor through a trusted connection. Each workflow must check active membership and role and roll back the whole transaction on error. Serialize competing image operations with a locking read on the same `Image` row **before** checking current assignments, submissions, cases or revisions. Use current locking reads for these checks and hold locks through commit.

| Rule | Constraint | Stored procedure or trigger |
| --- | --- | --- |
| BR01 · Access | Membership PK gives one role per project and user. User FKs preserve actor identity. | Lock and check the active user, membership and relevant catalog rows when authorizing a write. Only administrators manage grants. Scope reads by project and assignment. Annotator reads omit peer submissions and the reference answer. Audit role changes. |
| BR02 · Pairing | Slot check and both live uniqueness constraints. | `sp_assign_pair` inserts two distinct eligible annotators in one transaction. `sp_cancel_assignment` closes one pending assignment and records actor, time and reason. `sp_reassign` closes the current pending attempt, if any, and inserts its replacement in the same slot atomically. It can also fill an existing vacancy. |
| BR03 · Submission | Annotation PK allows one submission per assignment. | `sp_submit_annotation` checks the caller owns an uncancelled assignment and chooses an active label owned by the image's project. A submit racing a cancellation gets one result under the image lock. A recorded submission makes its assignment ineligible for cancellation. |
| BR04 · Routing | One open case per image. Revision PK prevents duplicate revision numbers. | In the same submission transaction, compare only the two occupied slots' annotations. With both present, create one dispute on a mismatch, sample a match once at the project audit rate, or append automatic revision 1. A repeated submission fails its assignment PK before routing again. |
| BR05 · Review | Open-case uniqueness, complete resolution fields and reason check. | `sp_resolve_review` locks the image and open case, verifies an eligible reviewer, excludes both submitting annotators and checks the chosen label is active in this project. Close the case and insert its revision together. A closed case is final. |
| BR06 · Correction | Composite case FK guarantees the case and revision belong to the same image. Unique case FK permits one result. | `sp_reopen_review` requires an existing approval, records the actor and reason, and opens a new correction case. Resolution appends the next revision under the image lock. Triggers reject updates and deletes on annotations and revisions. |
| BR07 · Publication | Version-item PK admits an image once. Its two composite FKs bind the release, image and revision to the same dataset. | Python `publish_version` checks manager access, selects eligible images and their latest revisions from one snapshot, inserts the items, and seals the version in one transaction. |
| BR08 · History | Restrictive FKs retain parents. Header timestamp and checksum must occur together. | Triggers enforce the seal on version headers and items. Export uses frozen label text, the immutable image digest and a fixed byte format. |

**Assignment example.** Image `(7,42)` starts with Ada in slot 1 and Bao in slot 2. Bao submits. The manager cancels Ada's pending assignment and assigns Chi to slot 1. Ada's row retains its original ID, slot, actor and cancellation reason. Bao's submission still counts. Chi's submission routes the image exactly once. Reject a late submission from Ada and any attempt to assign Bao to slot 1. If Chi cannot be assigned, the combined reassignment rolls back, including Ada's cancellation.

The label validator locks the dataset and active label and checks their project IDs on every annotation, revision and reference insert. The dataset and label guards prevent moving these records across projects. Reference rows are immutable once registered.

Assignment triggers allow only the one-time transition from pending to cancelled, verify the assignment has no annotation under the image lock, and reject deletes. Log assignment, cancellation, reassignment, review and approval events with their actor and image key in the same transaction. A reassignment event identifies both assignment IDs. Derive image workflow status in a view from occupied slots, annotations, open cases and revisions. Record workflow transitions in the audit log from the routines that cause them.

For catalog changes the API sets `@lf_actor` to the authenticated user ID on the writing connection and clears it even on rollback. System setup can leave the actor NULL. Membership triggers record grants, updates and revocations with the project and target user as the entity key. AppUser triggers record `USER_CREATED` after insert and `USER_ACTIVATED` or `USER_DEACTIVATED` only when `is_active` changes. The key is the affected user ID and detail contains only the resulting active flag. Neither credential field enters the log. AuditLog triggers reject updates and deletes.

## 4. Corrections and publication across tables

**BR06 · Case ownership.** Suppose case 4 exists only for image `(7,41)`. A revision for image `(7,42)` referencing case 4 must find the parent `ReviewCase(7,42,4)` and fails. If both images have a case 4, the reference unambiguously selects the one for image 42. Automatic decisions use NULL for `case_no` and retain the mandatory image FK. Closing a case and appending a revision in one transaction gives a resolved case exactly one result.

**BR07 · Release membership.** A version item `(dataset_id=7, version_no=2, image_no=42, revision_no=3)` must find both `DatasetVersion(7,2)` and `LabelRevision(7,42,3)`. A revision for image 41 or dataset 8 cannot satisfy that FK. The revision's own image FK guarantees the image exists. These constraints hold even when the same local numbers occur in several datasets.

**Publication transaction.**

1. Use InnoDB `REPEATABLE READ`. Call `sp_begin_version` to lock the dataset, check manager access and allocate the unsealed version header. After acquiring that lock, establish the first consistent read for eligibility. The publisher must use the same snapshot for all source reads, including catalog label text. Use ordinary consistent SELECTs to fetch the candidates, then insert their captured values. [MySQL consistent reads](https://dev.mysql.com/doc/refman/8.0/en/innodb-consistent-read.html)
2. Select images in this dataset with two uncancelled submitted slots, at least one approved revision, no open review or correction, and no reference row. Take the greatest `revision_no` per eligible image. Reference status and its project-valid answer are established before assignment. The reference answer is hidden from annotators.
3. Insert one item per selected image under that header. The item freezes the label spelling seen at publication. The image key permanently identifies the same source bytes. Registration fixes `Image.file_sha256`, an image trigger rejects attempts to change it, and replacement bytes require a new image number. This lets every item reference the immutable checksum without duplicating it across releases.
4. Serialize the captured rows using the CSV contract below. Store the digest and publication timestamp together as the single allowed header update, then commit. A failure rolls back header and items. Export and comparison accept only sealed versions.

**Seal enforcement.** A header insert trigger requires both seal fields to start NULL. A header update trigger accepts only NULL → populated for both fields, preserving every other column. A header delete trigger rejects all deletes. An item insert trigger locks its parent header and rejects a sealed parent. Item update and delete triggers always reject the operation. Assembly uses inserts only, and a failed assembly rolls back. These guards cover late inserts, edits, moving an item to another release, removal and reopening. Restrictive FKs prevent cascade paths around the triggers. [MySQL trigger syntax](https://dev.mysql.com/doc/refman/8.0/en/trigger-syntax.html)

**CSV contract.** Encode UTF-8 without BOM, use LF after every row including the last, and emit the literal header `dataset_id,image_no,image_sha256,revision_no,label`. Sort numerically by `image_no` within the requested dataset version. Write numbers in unsigned decimal without padding and digests in lowercase hexadecimal. Always enclose label text in double quotes, double each embedded quote, and preserve the stored text exactly. Export reads `VersionItem` and its immutable image digest. An empty release contains the header and LF. Store the SHA-256 of the exact serialized bytes in `csv_sha256`. On download, recompute it using the same serializer and fail on any mismatch.

**Decision source.** The `PublishedDecision` view joins the item's exact revision to its resolved case on all three key columns. A NULL case yields `AUTOMATIC`. Otherwise the case type yields `DISPUTE`, `AUDIT` or `CORRECTION`. Resolved cases and revisions are immutable. This keeps provenance available even after reopening. `compare_versions` matches two sealed releases of one dataset by image number. It returns `ADDED`, `REMOVED` and `CHANGED` rows in numeric order, with the revision, frozen label and source on each available side. The five CSV columns stay independent of this comparison metadata.

## 5. Normalization through 3NF

The unit of analysis is a base relation. Each field represents one value in its domain (1NF). The table lists the determinants for non-key facts and explains the dependencies that matter for 2NF and 3NF. A key in parentheses denotes the entire tuple.

| Relation | Candidate keys and dependencies |
| --- | --- |
| AppUser | Each candidate key, `user_id` or unique non-null `email`, determines `password_hash`, optional `password_iv`, `is_admin` and `is_active`. Neither credential field identifies an account or determines the other. |
| Project | `project_id` determines name, rate and status. |
| ProjectMember | `(project_id,user_id)` determines the project role. A user can have different roles in different projects. |
| Dataset | `dataset_id` determines owning project, name, status and both dataset counters. Project properties stay in Project. |
| Label | Both `label_id` and `(project_id,label_name)` identify a label and determine its active flag. |
| Image | `(dataset_id,image_no)` determines path, digest and both image counters. The local image number can recur in other datasets. |
| Assignment | `assignment_id` determines image, slot, assignee, assigning actor and cancellation facts for that attempt. A slot can have many historical assignees. |
| Annotation | `assignment_id` determines the submitted label and time. Assignee and image are obtained through Assignment. |
| ReferenceItem | `(dataset_id,image_no)` determines the verified label. |
| ReviewCase | `(dataset_id,image_no,case_no)` determines case type, opening time and resolution facts. Reviewer identity and reason describe one case. |
| LabelRevision | `(dataset_id,image_no,revision_no)` determines label, source case and approval time. A non-null scoped case also identifies its decision. The nullable case reference is a conditional unique key. |
| DatasetVersion | `(dataset_id,version_no)` determines publisher, publication time and CSV digest. |
| VersionItem | `(dataset_id,version_no,image_no)` determines revision and exported text. The same revision can be exported under a later catalog spelling. The item stores that release-time fact. The image digest depends only on the image key and lives in Image. |
| AuditLog | `log_id` determines actor, action, historical target, detail and time for one event. |

All non-key facts depend on a whole candidate key (2NF). Under these business dependencies, every nontrivial determinant of a non-prime attribute is a superkey (3NF). Project names and roles, current label text, image digests and current approval are each obtained from their owning relation or view. The generated live/open markers are physical indexing expressions and are excluded from the logical relations analyzed here.

In the daily view, `(project_id, activity_date)` determines both counts. Computing them from the approval history avoids storing duplicate totals or copying `project_id` from Dataset into LabelRevision. The view and the queue index introduce no new base-table dependencies.

### BCNF review

BCNF requires every determinant of a nontrivial functional dependency to be a superkey, including dependencies whose right side is part of a candidate key. The analysis below uses the business dependencies above and treats a missing value as absence of a fact. It excludes generated index markers and dependencies that hold only in a subset of rows. A foreign key is an inclusion constraint across tables. It does not by itself create a dependency between two non-key columns in the referencing table.

| Logical relations | Determinants to check | Conclusion under the stated dependencies |
| --- | --- | --- |
| AppUser, Label | AppUser has two candidate keys. Label has a global ID and an alternate project-scoped name. | Both determinants in each relation identify a whole row. An email identifies its account under the column collation. A name alone can recur in another project. |
| Project, Dataset, AuditLog | Project ID, dataset ID and event ID respectively | Each determines its own row. Project names can recur and one actor can produce many audit events. A dataset stores no copy of the project name. |
| ProjectMember, Image, ReferenceItem | Project and user, or dataset and image number | Neither component alone fixes the role, image or reference label. ReferenceItem contains no duplicate image metadata. |
| Assignment, Annotation | Assignment ID | A slot can be reassigned. The live-slot rule applies only to current attempts. The vote table obtains the image and annotator through the assignment. |
| ReviewCase, LabelRevision | Dataset and image plus the local case or revision number | One open case per image is conditional. A non-null scoped case identifies at most one revision. The nullable case number alone cannot identify a decision across datasets. |
| DatasetVersion, VersionItem | Dataset and version, plus image number for an item | A release fixes its header. A released image fixes the selected revision and spelling. The same revision can be released after a rename. |

Under this dependency set, all 14 logical relations satisfy BCNF. This is a design argument, not an inference from the sample rows. In the physical schema, cancellation time determines the generated live marker and resolution time determines the generated open marker. Neither timestamp is a superkey. Treating those expressions as independent stored business facts would invalidate the argument.

**Worked example.** Suppose VersionItem also stored the image digest. Then `(dataset_id, image_no) → file_sha256` would hold across releases. The determinant omits the version and cannot identify the item. Keeping the digest in Image removes that dependency. A join on the Image primary key recovers exactly one digest per version item through its mandatory revision and image references. Conversely, joining to the current Label name would lose the historical spelling after a rename. The frozen text belongs on the item.

## 6. Acceptance cases for implementation

| Exercise | Expected database result |
| --- | --- |
| Cancel twice, submit a cancelled attempt, or cancel after submission | Each invalid action fails. The original attempt and any recorded annotation remain queryable. |
| Race two final submissions or race cancellation against submission | The image lock serializes decisions. A complete pair produces one routing outcome. Cancellation and submission cannot both succeed for the same attempt. |
| Insert a revision with a case belonging only to another image | Composite FK rejects it. Reusing a resolved case for a second revision fails its unique constraint. |
| Insert a release item with a revision existing only in another dataset or image | Composite FK rejects it. A second item for the same image in that release fails the PK. |
| Publish with a reference image, a vacant slot and an open correction in the dataset | All three images are absent. An otherwise eligible image appears exactly once with its latest approved revision at the snapshot. |
| Publish V1 with “No parking”, reopen image 42, approve “No stopping”, publish V2, then rename the catalog label | V1 and V2 retain their respective spellings. Their comparison identifies image 42. Re-exporting V1 reproduces its original CSV bytes and digest. |
| Add an item after sealing, edit or delete a published item or header, or change the referenced image digest | Each write fails. A publication interrupted before sealing leaves no visible header or items. |
