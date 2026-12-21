# LabelForge frontend

## Local API workspace

Develop against backend commit 2fca72b or a compatible API. The frontend branch stays separate. For a new checkout follow backend/README.md in the backend worktree for initial setup. Use Node 24 and pnpm 11 in the frontend directory.

```powershell
pnpm install --frozen-lockfile
pnpm test
pnpm build
```

Vite forwards /api to http://127.0.0.1:8000. Set LABELFORGE_API_TARGET in .env.local to change that server. In production proxy /api on the same origin.

### First setup for 400 real images

Skip this section for an already imported demo. Use the backend virtual environment and MySQL 8.0.30+ from the backend setup guide. Install the requirements from both `backend/requirements.txt` and `data/requirements.txt`. These examples assume sibling worktrees and a bundle at `DatabaseProject-LabelForge/data/build`. Follow [data preparation](../data/README.md) if the bundle is missing. Never copy private CSVs or review sheets into the frontend.

Create a fresh schema once in MySQL on the intended server. Preserve existing databases and back up the backend's ignored `.env` and `.local/demo-accounts.md` privately before switching. The activation script updates both files.

```sql
CREATE DATABASE labelforge_400_demo CHARACTER SET utf8mb4;
```

Run in a new PowerShell window starting in `frontend`. Change 33306 to 3306 for a default MySQL installation. The image root contains the `images` subdirectory. Import and serving must use the same bundle.

```powershell
$bundle = (Resolve-Path ../data/build).Path.Replace('\','/')
Set-Location ../../LabelForge-backend
$py = ".venv/Scripts/python.exe"
$env:LF_DB_PORT = "33306"
$env:LF_DB_USER = "root"
try {
    $env:LF_DB_PASSWORD = [System.Net.NetworkCredential]::new("", (Read-Host "MySQL password" -AsSecureString)).Password
    & $py -m data.import_dataset --database labelforge_400_demo --bundle $bundle --init-schema
    if ($LASTEXITCODE) { throw "Import failed" }
    & $py -m data.seed_workflow --database labelforge_400_demo --bundle $bundle
    if ($LASTEXITCODE) { throw "Workflow seed failed" }
} finally {
    Remove-Item Env:LF_DB_PASSWORD, Env:LF_DB_USER -ErrorAction SilentlyContinue
}
& $py -m backend.setup_dev --port 33306 --database labelforge_400_demo --image-root $bundle --activate-demo-logins
```

Start or restart FastAPI after activation. Use the generated local passwords for `admin`, `manager`, `alice`, `bao`, `chi` and `reviewer` at `@example.invalid`. The separate `--seed-demo` option creates 12 color samples across two datasets and uses `@example.test`. Keep these in separate schemas and image directories.

### Restart this Windows demo

The following paths assume the backend worktree is a sibling of DatabaseProject-LabelForge. Run each block in its own PowerShell window starting in the frontend directory. Only start services that are stopped. Never rerun database initialization to restart.

1. MySQL portable on 33306 (local only).

```powershell
Set-Location ../../LabelForge-backend
$base = (Resolve-Path .local/mysql-8.4.6-winx64).Path
& "$base/bin/mysqld.exe" --no-defaults "--basedir=$base" "--datadir=$PWD/.local/db" --port=33306 --bind-address=127.0.0.1 --mysqlx=OFF --console
```

2. FastAPI on 8000.

```powershell
Set-Location ../../LabelForge-backend
.venv/Scripts/python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

3. Frontend on 5174.

```powershell
pnpm dev --host 127.0.0.1 --port 5174 --strictPort
```

Open http://127.0.0.1:5174 and sign in using the generated backend .local/demo-accounts.md file. Keep .local and .env private. The live UI gets all image states and labels from FastAPI. No prototype sync step is needed.

The optional read-only integration test detects the seed from the generated account file. It expects six accounts, V1 and V2, and either one 400-image dataset with 12 labels or the original two color datasets. It checks all 400 PNG responses on the photo seed. Run before changing demo data. Set `LF_DEMO_PORT` only if the local frontend uses a different port. Without `LF_DEMO_ACCOUNTS`, the integration test is skipped.

```powershell
$env:LF_DEMO_ACCOUNTS="../../LabelForge-backend/.local/demo-accounts.md"
pnpm test
Remove-Item Env:LF_DEMO_ACCOUNTS
```

## API behavior

- POST /api/auth/token receives form credentials. The bearer token stays in memory until sign-out or reload. GET /api/auth/me and /api/projects determine access. Projects supply datasets and labels.
- Annotators fetch /tasks and protected image blobs. Only pending tasks accept submissions. The client rejects unexpected task fields and never requests peer or reference data in the annotator workspace.
- Reviewers see open cases with both submitted labels and any previous approval. Submit a decision or reopen an approval using the image number and a reason.
- Managers filter statuses from ImageWorkflow, upload PNGs, assign pairs, read reviews, compare or export versions, publish and inspect project analytics. Admin accounts without datasets see audit history.
- The frontend uses dataset_id plus image_no for image requests. Each case and version is scoped to its parent. The API controls eligibility, routing, permissions and immutable release content.

## Vietnam traffic sign photos (isolated prototype)

Run `pnpm demo` on port 5175 for the previous local-only prototype. It uses simulated roles and browser storage, never seeded database records. Exit the annotation task before selecting another demo role. Do not use it for real annotator evaluation.

From the repository root with Python 3 and Pillow installed, run these commands once. Skip download and preparation if data/build already contains the reviewed bundle. Keep existing IDs intact.

```sh
python data/preparation/download.py --count 600 --workers 8
python data/preparation/prepare.py --limit 400 --classes 12 --min-side 24
python data/preparation/validate.py data/build
python frontend/scripts/sync_signs.py
```

Reload the app after syncing. The default view uses 400 real PNG crops and Vietnamese class names. Browse Images to preview a photo and start annotating it. Both Khánh and Minh start with all 400 photos pending. Switch profiles to submit a second independent vote. Completed approvals can be published and compared. Photo CSV exports include original PNG checksums.

The sync script copies only the cropped photos, public catalog and attribution into the ignored public/vn-signs folder. Never place raw files or private annotations there. The local server exposes all synced photos. Replace this with authenticated access before deployment. The original dataset is [Vietnam Traffic Sign by thanhhiepvos](https://huggingface.co/datasets/thanhhiepvos/vietnam_traffic_sign). Cropped, filtered, renumbered PNGs retain [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/).

Real-photo progress is saved under a separate per-bundle key. Append `?demo=svg` to the URL for the original synthetic workspace. The SVG demo also runs when the local catalog is absent.

## Original SVG demo

The app opens as the demo manager. Navigation switches demo roles automatically. Sign out to pick a profile. This mock has no security boundary. Use synthetic data only. Changes persist in this browser under `labelforge.demo.v1` on the current origin.

1. Open Annotate. Pick a label for image 2 as Khánh. Switch to Minh in the top bar and submit a different label for image 2.
2. Open Review and resolve the dispute with a reason. Use Open a correction to revisit an approved image.
3. Publish in Versions. Compare against the previous version. Existing snapshots keep their original labels. Demo CSV omits real digests.
4. Create a project or dataset to try assignment with 12 samples. The initial 400 records reuse 12 SVG illustrations. The initial audit rate for matching votes is simulated at 10%.


## Demo walkthrough with the team seed

1. Sign in as the manager. On Dashboard, confirm 400 images. The original bundle without verified references starts with 359 approved, 11 in review, 10 in progress, 10 assigned and 10 vacant. The color demo also has unassigned images and supports switching datasets.
2. Open Images for thumbnails. Assignments shows the list view. Search by image number and filter by workflow or assignee. Manage opens pairing, cancellation, replacement and history. Register a verified reference only before assigning work.
3. Compare versions defaults to the two most recent releases in chronological order. For the photo bundle with no verified references, image 2 changes, image 4 is removed and image 400 is added. Download each frozen CSV from Versions.
4. Analytics covers the current project. The inclusive UTC date range applies to submissions, reviews and reference checks. Current backlog counts are independent of the date filter. Reference accuracy requires verified items and completed checks. Never use source suggestions as verified answers.
5. Sign in separately as Alice or Bao. The pending queue only contains the current user's work. Use arrow keys to move, keys 1–9, 0, - and = for the first 12 choices, and zoom controls to inspect the image. Selections are drafts until confirmed. Drafts survive page changes and in-app refresh within the same login. Sign-out, session expiry and browser reload clear them. Chi starts with no pending tasks in the photo seed.
6. As reviewer, inspect both annotations and give a reason for the decision. Corrections lists approved images. Reopening one creates a case. The old release remains unchanged.
7. Administrators can create and deactivate accounts, grant and revoke project roles, and inspect the audit trail. Search and filter the current batch of up to 500 entries. Older events fetches the next batch.

Use a disposable database for any live submission, approval or publication. The read-only presentation can use the seeded workflow as-is. Sign out before switching accounts. Browser refresh clears the session.
