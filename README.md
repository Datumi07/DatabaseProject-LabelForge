# LabelForge · COMP3030

**Collaborative Image Annotation, Quality Control and Dataset Versioning**

**VinUniversity · COMP3030 Databases and Database Systems · Fall 2026**  
Database design and implementation

## Brief Description

Two annotators label the same traffic sign as “No parking.” A reviewer later discovers that the correct label is “No stopping.” Which dataset release contains the error? Who corrected it, and can the team reproduce the original export?

LabelForge helps computer vision teams manage independent labeling, resolve disagreements, audit matching submissions and publish versioned datasets. MySQL preserves each original submission and every approval decision so a correction can appear in a new release without changing an earlier one.

The application supports **single-label image classification**. Model training, automatic prediction and bounding-box editing are outside the project scope.

## What changed between releases?

In the [400-image teaching demo](docs/reproduce.md), V1 and V2 each contain 359 images. Image 2 changed labels after review, image 4 left the release while its correction was open, and image 400 entered V2. Exporting V1 again produced the same CSV bytes.

![Compare versions showing one changed label, one removal and one addition](docs/paper/figures/09_version_comparison.png)

The public quick start below uses 12 color samples. The photo demo requires the separate teaching kit.

## Run LabelForge locally

Use MySQL 8.0.30+ with InnoDB, Python 3.10+, Node 24 and pnpm 11. Start MySQL first. The commands below use Windows PowerShell and the default MySQL port 3306.

| Goal | Where to start |
| --- | --- |
| Try the app without downloading photos | Follow the quick start below. |
| Present the 400-image project | Follow step 1 below, then [import and activate the photo demo](backend/README.md#running-with-the-real-400-image-traffic-sign-demo) **instead of** step 2. Continue at step 3. |
| Review the design | [Design document (PDF)](docs/design.pdf) · [Design and task division (Markdown)](docs/design.md) · [ERD and keys](docs/erd-and-relational-schema.md) · [MySQL DDL](database/schema.sql) |
| Prepare a design snapshot | Run `python tools/build_design.py .local/design.md` from the repository root with a fresh output name. Review the rendered Mermaid diagrams and key constraints before submission. |
| Check data and query performance | [Team bundle checks](data/README.md#check-the-teams-400-image-demo) · [36 months of activity](data/README.md#reproduce-36-months-of-analytics) · [Benchmark run 1](benchmark/README.md) · [Run 2 used on slide 14](benchmark/final/README.md) · [Integration checks](docs/verification/integration.md) |
| Rebuild the submitted figures | [Private kit and fresh schema instructions](docs/reproduce.md) · [Integrated checks](docs/verification/final-checks.md) |
| Reproduce the evaluation | [Report PDF](docs/paper/report.pdf) · [LaTeX source](docs/paper/report.tex) · [Release checks](docs/reproduce.md#verify-a-release) · [Tests](#run-the-release-tests) |

### 1. Install dependencies

```powershell
git clone https://github.com/Datumi07/DatabaseProject-LabelForge.git
cd DatabaseProject-LabelForge
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt -r data/requirements.txt
cd frontend
pnpm install --frozen-lockfile
pnpm build
cd ..
```

### 2. Create the small demo once

Use a local MySQL administrator for setup. This command creates a database, configures three service accounts and generates six application logins. Use a dedicated development server. Setup can change passwords for existing service accounts with the same names.

```powershell
.venv\Scripts\python.exe -m backend.setup_dev --database labelforge_color_demo --seed-demo
```

The two datasets contain 10 and 2 color samples. The PNG files go under `data/demo`. Keep `.env`, `.local/demo-accounts.md` and private dataset files out of Git.

### 3. Start the API and UI

In the first terminal, from the repository root, run

```powershell
.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

In a second terminal at the repository root, run

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
cd frontend
pnpm dev --host 127.0.0.1 --port 5174 --strictPort
```

Open [LabelForge](http://127.0.0.1:5174) and use the manager email and password from `.local/demo-accounts.md`. Open **Compare versions** to see V1 and V2. For later sessions, start MySQL and repeat only step 3. See [API setup](backend/README.md) and [frontend tests](frontend/README.md) for troubleshooting.

## Documentation map

| Location | Purpose |
| --- | --- |
| [Design](docs/design.md) and [workflow](docs/workflow.md) | Requirements, actors, transaction ownership and procedure signatures |
| [ERD](docs/erd/) and [schema notes](docs/erd-and-relational-schema.md) | Diagrams, keys, dependencies and business rules |
| [Paper](docs/paper/) | Public report, LaTeX sources and figures |
| [Verification](docs/verification/test-plan.md) | Test commands, historical runs and service grants |
| [Reproduction](docs/reproduce.md) | Prepare the photo fixtures and compare release bytes |

### Build the public report

From the repository root, run the following with XeLaTeX, latexmk, Latin Modern and Nimbus Roman or TeX Gyre Termes installed.

```sh
cd docs/paper
latexmk -xelatex -interaction=nonstopmode -halt-on-error report.tex
```

Keep the repository layout when building. The source reads [schema.sql](database/schema.sql) directly. Review the listing line ranges after DDL edits. The public edition omits student numbers, the private font bundle and selected photo screens. Its test results refer to the revisions cited in the paper.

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
- **Performance** — Compare review queue latency and rows examined with and without the review queue index. Use EXPLAIN ANALYZE on the same seeded workload.
- **Portability** — Provide schema scripts, sample records and documented tests. Docker Compose remains a proposed extension. Keep credentials and private datasets out of Git.

## Database design

The [relational schema](docs/erd-and-relational-schema.md) and [ERD](docs/erd/erd.svg) describe 14 tables, their keys, participation rules and [BCNF analysis](docs/erd-and-relational-schema.md#bcnf-review). The [MySQL DDL](database/schema.sql) also defines the `ImageWorkflow`, `PublishedDecision` and `DailyProjectApproval` views. Existing installations at `3a10cb1` need the [one-time upgrade](backend/README.md#upgrading-from-3a10cb1) before running setup.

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

[28 December verification](docs/verification/final-checks.md) · 52 Python and 18 web cases passed with zero skips on MySQL 8.0.46. The 80 concurrency trials belong to four cases. The live test used the color demo.

The [release tests](tests/test_releases.py) use synthetic records and image checksums. You can run the entire suite without downloading traffic sign photos. For the optional demo dataset, see the [data notes](data/README.md).

| Function in [backend/releases.py](backend/releases.py) | What the tests check |
| --- | --- |
| `serialize_csv()` | Exact output bytes for empty releases, numeric ordering, Vietnamese text, quotes and line breaks |
| `publish_version()` | Manager access, concurrent version allocation, exclusion of open corrections and rollback after failure |
| `export_version()` | Reproducing an earlier release after a correction and detecting a checksum mismatch |
| `compare_versions()` | Added, removed and changed images, including decision sources and label renames |

See the [test plan and runner](docs/verification/test-plan.md) for the scope of each check. Run `python scripts/run_all_tests.py` for offline checks. After setting the test variables below and installing frontend dependencies, use `python scripts/run_all_tests.py --full` to include MySQL, HTTP and the production build.

The [direct SQL suite](tests/test_ddl.py) isolates MySQL errors from application checks. To run it alone after setting the variables below, use `python -m unittest tests.test_ddl -v`. The full runner repeats each of four concurrency cases 20 times. Set `--race-rounds 50` for a longer run. Trials reuse the schema with a new dataset and two new connections each time.

### Full suite

Install step 1 dependencies first. Use a disposable local MySQL instance. The [API tests](tests/test_api.py) create temporary users and grants, and all three integration suites create temporary schemas. See [test privileges](backend/README.md). Keep these variables in a separate PowerShell window.

```powershell
$env:LF_TEST_HOST = "127.0.0.1"
$env:LF_TEST_PORT = "3306"
$env:LF_TEST_USER = Read-Host "Local MySQL test administrator"
try {
    $env:LF_TEST_PASSWORD = [System.Net.NetworkCredential]::new("", (Read-Host "Password" -AsSecureString)).Password
    .venv\Scripts\python.exe -m unittest discover -s tests -v
} finally {
    Remove-Item Env:LF_TEST_PASSWORD, Env:LF_TEST_USER, Env:LF_TEST_HOST, Env:LF_TEST_PORT -ErrorAction SilentlyContinue
}
```

Check the skipped count. Without `LF_TEST_HOST`, Python discovery runs the CSV test and two input validation tests. See [frontend tests](frontend/README.md) to exercise the running API through Vite.

## Tech stack

React, TypeScript and Recharts provide the interface. FastAPI authenticates requests and calls MySQL through Connector/Python. InnoDB stores workflow history, file paths and digests. The API reads the PNGs from local storage and verifies their contents before serving them.

## Team Members and Roles

See [task division](docs/design.md#task-division) for individual responsibilities.

## Project Timeline & Deadlines

| Dates (2026–2027) | Activity or deliverable |
| --- | --- |
| 7–13 December | Register the team, select the project topic and publish the proposal on GitHub. |
| 14–18 December | Review other teams’ proposals and provide peer feedback. |
| 19 December 2026 – 1 January 2027 | Design and implement the database, test annotation and review workflows, and prepare the report, slides and demo. |
| **28 December 2026, 23:59** | **Design document due** with the ERD, SQL DDL and division of tasks. |
| **1 January 2027, 23:59** | **Final project and presentation slides due.** |
| **4 and 8 January 2027** | **Final presentations and Q&A.** Each group presents in one session. The teaching team will announce group assignments and the speaking order. |

**Demo goal.** Publish V1, correct a shared labeling error and publish V2. Show that the comparison identifies the corrected image and that exporting V1 again produces the original CSV checksum.
