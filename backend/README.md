# LabelForge API

Run commands from the repository root. The server uses the existing [MySQL schema](../database/schema.sql), [workflow procedures](../docs/workflow.md) and [release functions](releases.py).

## Local setup

Use Python 3.10+ and a fresh MySQL 8.0.30+ development database with the schema installed once. Use a dedicated database per development environment.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
```

### Quick 1-command setup (recommended for teammates)

With MySQL 8.0.30+ running locally, bootstrap the database, `schema.sql`, the three least-privilege MySQL accounts, `.env`, and optional demo accounts in one command (prompts securely for your MySQL admin password, or reads `LF_ADMIN_PASSWORD`):

```powershell
.venv\Scripts\python.exe -m backend.setup_dev --seed-demo
```

A fresh color demo writes PNGs to `data/demo/images`, leaving `data/build` available for real photos. Existing seeded databases keep their configured path. Use `--image-root` for a custom location. Before switching databases, save the current `.env` and `.local/demo-accounts.md` privately. Setup updates these files.

Generated demo logins are written locally to `.local/demo-accounts.md` (gitignored). Omit `--seed-demo` for an empty installation.

`--seed-demo` creates 6 users, 1 project (`Traffic Signs Demo`, `audit_rate=0.10`), 3 labels (`No parking`, `No stopping`, `Speed limit 50`), and 2 datasets:
- **Dataset 1 (10 images):** covers all 6 `workflow_status` values (`UNASSIGNED`, `ASSIGNED`, `IN_PROGRESS`, `VACANT`, `IN_REVIEW` open `DISPUTE`, `APPROVED`), 1 hidden `ReferenceItem` (image 9), resolved `DISPUTE` / `AUDIT` / `CORRECTION` history, audit log entries, and sealed releases **V1 & V2** (compare V1→V2 shows image 1 `CHANGED` and image 3 `ADDED`).
- **Dataset 2 (2 images):** untouched (`UNASSIGNED`) so frontend caching can verify composite keys `(2, 1)` vs `(1, 1)`.

### Running with the real 400-image traffic sign demo

1. Obtain the team's reviewed `data/build` bundle (400 PNG crops, 12 Vietnamese traffic sign classes) and keep it outside Git. If you need to generate it locally from the [Vietnam Traffic Sign dataset](https://huggingface.co/datasets/thanhhiepvos/vietnam_traffic_sign) (see [data/README.md](../data/README.md)), run from the repository root:

```powershell
.venv\Scripts\python.exe -m pip install -r data/requirements.txt
.venv\Scripts\python.exe data/preparation/download.py --count 600 --workers 4
.venv\Scripts\python.exe data/preparation/prepare.py --limit 400 --classes 12 --min-side 24
.venv\Scripts\python.exe data/preparation/validate.py data/build
```

Use the same reviewed `data/build` bundle across all demo machines. If you already have an existing `.env` or `.local/demo-accounts.md` for another schema, back them up privately before switching.

2. Create a fresh dedicated database ending in `_demo` (for example `labelforge_400_demo`):

```sql
CREATE DATABASE labelforge_400_demo CHARACTER SET utf8mb4;
```

Then import the 400 images + 12 classes and seed the reproducible workflow (pass `--bundle path/to/build` or set `$env:LF_DB_PORT = "33306"` if your bundle or MySQL port differs from the defaults). The `finally` block clears both `LF_DB_USER` and `LF_DB_PASSWORD` so FastAPI never inherits your setup credentials:

```powershell
$env:LF_DB_USER = "root"
try {
    $env:LF_DB_PASSWORD = [System.Net.NetworkCredential]::new("", (Read-Host "MySQL password" -AsSecureString)).Password
    .venv\Scripts\python.exe -m data.import_dataset --database labelforge_400_demo --init-schema
    if ($LASTEXITCODE) { throw "Import failed" }
    .venv\Scripts\python.exe -m data.seed_workflow --database labelforge_400_demo
    if ($LASTEXITCODE) { throw "Workflow seed failed" }
} finally {
    Remove-Item Env:LF_DB_PASSWORD, Env:LF_DB_USER -ErrorAction SilentlyContinue
}
```

3. Provision the three least-privilege MySQL accounts, update `.env` to point at `labelforge_400_demo` + `data/build`, replace the disabled `'!'` fixture hashes created by `data.seed_workflow` with random Argon2 logins, and ensure `admin@example.invalid` exists (add `--port 33306` if using portable MySQL):

```powershell
.venv\Scripts\python.exe -m backend.setup_dev --database labelforge_400_demo --image-root data/build --activate-demo-logins
```

All six logins (`admin`, `manager`, `alice`, `bao`, `chi`, `reviewer` `@example.invalid`) are written locally to `.local/demo-accounts.md` (gitignored). Running `--activate-demo-logins` again leaves already-activated passwords unchanged.

4. Start FastAPI and verify:

```powershell
.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir backend
```

Open [health](http://127.0.0.1:8000/health) (`{"status":"ok","database":"connected"}`) and [Swagger](http://127.0.0.1:8000/docs). The React frontend runs separately on `http://127.0.0.1:5174` and proxies `/api` to `http://127.0.0.1:8000` (see [frontend/README.md](../frontend/README.md)).

### Manual setup

Put the generated random signing key and your own service credentials into an untracked `.env` at the repository root (copy from `.env.example`). Replace every placeholder. A relative image root resolves from the repository root and contains an `images/` subdirectory.

```dotenv
LF_DB_HOST=127.0.0.1
LF_DB_PORT=3306
LF_DB_NAME=labelforge
LF_DB_USER=lf_db
LF_DB_PASSWORD=
LF_WORKFLOW_USER=lf_workflow_api
LF_WORKFLOW_PASSWORD=
LF_PUBLISHER_USER=lf_publisher
LF_PUBLISHER_PASSWORD=
LF_JWT_SECRET=
LF_ENC_KEY=
LF_IMAGE_ROOT=data/build
LF_ORIGINS=http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174
```

Provision three MySQL users for the server. Keep database administration credentials outside this file.

| Connection | Required privileges on the selected schema |
| --- | --- |
| DB | SELECT on catalog and workflow data, ImageWorkflow, DailyProjectApproval, AuditLog and published metadata. INSERT on AppUser(email,password_hash,password_iv), Project(name,audit_rate,status), Dataset(project_id,name,status), Label(project_id,label_name,is_active), ProjectMember, Image(dataset_id,file_path,file_sha256) and ReferenceItem. UPDATE on AppUser(is_active), Project(name,audit_rate,status), Dataset(name,status), Label(label_name,is_active), ProjectMember(project_role). DELETE on ProjectMember, Project, Dataset and Label. |
| WORKFLOW | EXECUTE on the six public workflow procedures. See [workflow_role.sql](../database/workflow_role.sql). If using a role, enable it by default for the account. |
| PUBLISHER | EXECUTE on sp_begin_version, INSERT on VersionItem, UPDATE on DatasetVersion(published_at,csv_sha256) SELECT on AppUser(user_id, is_active) and SELECT on Dataset, ProjectMember, LabelRevision, Label, Image, Assignment, Annotation, ReferenceItem, ReviewCase, DatasetVersion, VersionItem and PublishedDecision. |

### Upgrading from 3a10cb1

For a new database use `schema.sql` as usual. For an existing installation, back up the database and pause writes. As the schema owner, select the target database and run [upgrade_3a10cb1.sql](../database/upgrade_3a10cb1.sql) once in a dedicated session with stop-on-error enabled. MySQL commits DDL implicitly. The script preserves existing hashes and leaves IVs NULL. Rerun `python -m backend.setup_dev` with the original host, port, database and service account configuration to refresh grants, create `LF_ENC_KEY` if missing and encrypt the existing hashes. Nobody can sign in between the two steps. Setup skips DDL on populated databases.

- Passwords are stored encrypted with `LF_ENC_KEY` and a per-row `password_iv`. Accounts with a NULL IV, including `!` and `x` fixtures, cannot sign in. API payloads are unchanged.
- Wrap AppUser and ProjectMember writes in `audited_transaction(db, actor.user_id)`. It passes the authenticated user to triggers through `@lf_actor` and clears it on exit. Account events expose only the target ID and active flag. Bootstrap actions can have a NULL actor.
- Query `DailyProjectApproval` with an authorized project ID for UTC daily initial approvals and corrections. The view excludes reference images. The existing analytics endpoint still reports current workflow totals, including reference tasks, separately from reference accuracy.

### First administrator

For an empty installation, generate the first administrator's Argon2 hash locally.

```powershell
.venv\Scripts\python.exe -c "from getpass import getpass; from pwdlib import PasswordHash; print(PasswordHash.recommended().hash(getpass()))"
```

Set `LF_ENC_KEY` to 64 hex characters (`python -c "import secrets; print(secrets.token_hex(32))"`). Passwords are Argon2id hashes wrapped in MySQL `AES_ENCRYPT` (AES-256-CBC, random IV per row). Keep this key: without it nobody can sign in, and it cannot be recovered. Use your setup account once to insert the first administrator, replacing the three placeholders:

```sql
SET block_encryption_mode = 'aes-256-cbc';
SET @iv = RANDOM_BYTES(16);
INSERT INTO AppUser(email, password_hash, password_iv, is_admin)
VALUES ('you@example.com', AES_ENCRYPT('<argon2 hash>', UNHEX('<LF_ENC_KEY>'), @iv), @iv, 1);
```
 The API can then create ordinary users and grant roles. The separate data simulation uses disabled password hashes (`!`). Those fixtures require deliberate credential provisioning to log in.

```powershell
.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir backend
```

Check [health](http://127.0.0.1:8000/health), open [Swagger](http://127.0.0.1:8000/docs) and select **Authorize**. Use email as username. The [OpenAPI JSON](http://127.0.0.1:8000/openapi.json) lists request and response schemas.

## Frontend contract

Use `http://127.0.0.1:8000/api` as the development base URL. The default origin allowlist supports Vite on ports 5173 and 5174. Dates are UTC. All IDs come from the API.

1. POST `/auth/token` with form fields `username` and `password` encoded as `application/x-www-form-urlencoded`. Send `Authorization: Bearer <access_token>` on subsequent requests. The token expires after one hour. Call GET `/auth/me` and GET `/projects` to read account details and the role in each project.
2. GET `/projects/{project_id}/datasets` and GET `/projects/{project_id}/labels`. Offer active labels for new submissions. Managers can create and update catalog records. PUT replaces the editable fields. Archive a referenced record instead of deleting it. Removing, demoting, or deactivating a project's sole active manager is rejected with `409`.
3. Managers upload a PNG using multipart field `file` to POST `/datasets/{dataset_id}/images`. Call GET `/datasets/{dataset_id}/images` to see each image's `workflow_status`, `revision_no` and current `approved_label_id` (null until approved). If needed, register a hidden reference before assigning (`GET /datasets/{dataset_id}/references` lists references for managers only). POST `/datasets/{dataset_id}/images/{image_no}/assignments` with `first_annotator` and `second_annotator`. Use GET `/datasets/{dataset_id}/assignments` for assignment IDs and cancellation history.
4. Annotators call GET `/datasets/{dataset_id}/tasks`. Each row contains `dataset_id`, `image_no`, `assignment_id`, `label_id` and `submitted_at`. A null label means pending. Fetch `/datasets/{dataset_id}/images/{image_no}/content` with the bearer header, then create an object URL from the blob for the image element.
5. Keep editable drafts and any undo timer in the client. For each confirmed task, POST `/datasets/{dataset_id}/images/{image_no}/annotations` with JSON `{"assignment_id":1,"label_id":2}`. Success returns 204 with an empty body. Each call commits independently. After an interrupted batch, reload tasks and retry only pending rows. Submitted annotations are immutable.
6. Reviewers and managers GET `/datasets/{dataset_id}/reviews` (reviewers never see cases they annotated). POST `/datasets/{dataset_id}/images/{image_no}/reviews/{case_no}/resolve` with `label_id` and `reason`. A reviewer can reopen a previously approved image they did not annotate by POSTing `reason` to `/datasets/{dataset_id}/images/{image_no}/corrections` (reopening an image the reviewer annotated returns `403`). Refresh the queue for the allocated case number.
7. Managers POST `/datasets/{dataset_id}/versions` to publish and GET the same path to list. Append `/compare?before=1&after=2` to compare, or `/1/csv` to download version 1 as bytes. Use GET `/projects/{project_id}/analytics` with optional ISO UTC start and end for activity metrics. Backlog and approved counts show current state.

Keep the full image key in the frontend cache. A case or revision additionally requires its local number. Each version number is scoped to a dataset. For example, image 1 in dataset 2 is a different resource from image 1 in dataset 1.

### Search, sort and limits

List routes take optional `q`, `sort` and `order=asc|desc`. Search is parameterized; sort names come from a fixed list per route and anything else returns 422.

| Route | `q` matches | `sort` |
| --- | --- | --- |
| `/projects`, `/admin/projects` | name | `project_id`, `name`, `status` |
| `/projects/{id}/datasets` | name | `dataset_id`, `name`, `status` |
| `/projects/{id}/labels` | label_name | `label_id`, `label_name`, `is_active` |
| `/users` | email | `user_id`, `email`, `is_active` |
| `/datasets/{id}/images` | image number | `image_no`, `workflow_status` |
| `/datasets/{id}/reviews` | image number, case type, reason | `opened_at`, `image_no`, `case_type` |

PUT on a project or dataset requires `status`; PUT on a label requires `is_active`. New label names cannot start with `=`, `+`, `-`, `@`, tab or carriage return. Publishing an archived dataset returns 409. After 5 failed sign-ins for one email and client address within 15 minutes, the API returns 429 with `Retry-After`. The counter is held in memory, so run a single API worker. Behind the Vite proxy all clients share one address, so anyone who knows an email can lock it for that window.

Managers GET `/projects/{project_id}/analytics/trends?granularity=day|month|year` for `period`, `initial_approvals`, `corrections`, `cumulative_approvals` and `previous_approvals`. Reference images are excluded.

Handle 401 by signing in again, 403 by checking membership, 404 for missing records and 409 by reloading state. Validation errors use 422. Never send an actor ID. The server reads it from the token.

## Tests

Use a separate test account with `CREATE DATABASE`, `DROP`, `CREATE USER`, and `GRANT OPTION` privileges so `tests/test_api.py` runs every HTTP route through three temporary least-privilege accounts matching production grants (and drops them on completion). Set `LF_TEST_HOST`, `LF_TEST_PORT`, `LF_TEST_USER`, and `LF_TEST_PASSWORD` in the test shell. Without `LF_TEST_HOST`, database tests are skipped.

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

### Existing publisher permissions

Use distinct usernames for all three service accounts. Setup rejects duplicate usernames before changing those accounts. See the [December 28 publisher checks](../docs/verification/final-checks.md#publisher-scope) for fresh-account results.

The [December 24 grant capture](../docs/verification/grants-integrated.txt) predates the column restriction. Fresh publisher accounts only need user_id and is_active on AppUser. MySQL grants accumulate. Provisioning alone does not remove old privileges. For existing installations review SHOW GRANTS for both host entries and all roles. On a dedicated local instance, replace any older table-wide AppUser SELECT grant with the two-column grant before testing publication. Keep the separate authentication account for credential handling.
