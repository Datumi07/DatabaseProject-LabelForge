# Vietnam traffic signs for LabelForge

Traffic sign images are optional demo data. The [release tests](../README.md#run-the-release-tests) create their own records and use synthetic checksums. The optional preparation scripts run independently of the database tests.

## Using an existing demo bundle

If you already have cropped PNGs and CSVs from an earlier demo, keep the original bundle intact. Treat its image and label numbers as local references when loading records into the [MySQL schema](../database/schema.sql).

1. Create the project and dataset. Match the names in `labels.csv` to labels in that project and record the corresponding database IDs.
2. Check each file in `images.csv` against its SHA-256 digest. Resolve the path relative to the bundle root and convert the hexadecimal digest with `UNHEX()` for storage in `Image.file_sha256`.
3. Omit `image_no` when inserting each image. Read the allocated number in the same transaction and retain the mapping from bundle numbers to committed image keys. Follow the [local number allocation protocol](../docs/erd-and-relational-schema.md#local-number-allocation).
4. Before assigning work, use the image and label mappings to register verified answers from `private/reference_items.csv` in `ReferenceItem`. Keep review sheets and source labels private. Annotators submit their own answers independently.

## Source and reuse

[Vietnam Traffic Sign by thanhhiepvos](https://huggingface.co/datasets/thanhhiepvos/vietnam_traffic_sign/tree/d869116a5f89e9ba2aa36b1c0582a39c310e3d0c/archive)
is marked [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/).
Changes include bounding-box cropping, filtering, renumbering and PNG conversion.
Retain attribution, source, license and modification notes when sharing adapted images under the same license. Generated files stay local by default.

## Optional preparation from the repository root

```sh
python -m pip install -r data/requirements.txt
python data/preparation/download.py --count 600 --workers 4
python data/preparation/prepare.py --limit 400 --classes 12 --min-side 24
python data/preparation/validate.py data/build
```

An existing reviewed build needs only validation. Preparation reads every JPEG in data/raw, skips small and duplicate crops, and refuses to overwrite a build. Use --out data/build2 for a different selection. Empty YOLO annotations are valid. Check private/review_*.jpg against private/source.csv and fill private/reference_items.csv manually. Never transfer reference IDs between builds without comparing file digests. Only serve authorized PNGs.

## Load a reviewed demo and simulate the workflow

Use Python 3.10+ and a **new, empty MySQL 8.0.30+ database**. Run the following SQL once in MySQL Workbench using an account authorized to create a database.

```sql
CREATE DATABASE labelforge_demo CHARACTER SET utf8mb4;
```

From the repository root in PowerShell, use a local setup account with DDL and routine privileges. Do not give those privileges to the application.

```powershell
python -m pip install -r data/requirements.txt
$env:LF_DB_USER = Read-Host "MySQL user"
try {
    $env:LF_DB_PASSWORD = [System.Net.NetworkCredential]::new("", (Read-Host "MySQL password" -AsSecureString)).Password
    python -m data.import_dataset --database labelforge_demo --init-schema
    if ($LASTEXITCODE) { throw "Import failed. Check the schema and bundle before continuing." }
    python -m data.seed_workflow --database labelforge_demo
    if ($LASTEXITCODE) { throw "Workflow seed failed. Inspect the output before retrying." }
} finally {
    Remove-Item Env:LF_DB_PASSWORD, Env:LF_DB_USER -ErrorAction SilentlyContinue
}
```

Check each command succeeds before continuing. Host defaults to 127.0.0.1, port to 3306. Override LF_DB_HOST and LF_DB_PORT if necessary. Add --bundle path/to/build to both commands for a different folder. Use the **same** reviewed folder on every machine. Neither the reviewed images nor the answer keys are in Git.

- Omit --init-schema only if the current schema has already been installed. DDL commits separately. The import validates PNG digests and inserts project, dataset, labels, images and references in one transaction. It translates CSV IDs to generated database IDs. To inspect the real data without simulated activity, stop after import.
- The optional seed command requires private/source.csv, at least 12 regular images and two labels. It creates five synthetic identities with unusable password hashes, not login credentials. It uses source suggestions to simulate submissions and introduces deliberate disagreements and a wrong agreement. This is test data, not measured annotator performance or a verified public release.
- The simulation calls the workflow procedures, varies the demo audit rate for deterministic routing and leaves it at 10%. It compares two releases, checks V1 bytes and excludes references. Review the printed image numbers for the three changes. Approved counts include approved reference tasks.
- Each workflow call commits separately. If a run fails midway, use a fresh database ending in _demo and rerun both steps. Neither tool resets the database or overwrites an existing demo.

## Check the team's 400-image demo

Extract a team archive locally. Pass the directory containing images.csv as the bundle root. Run from the repository root after installing data/requirements.txt.

    python -m data.verify_demo --bundle data/build --variant reviewed
    python -m data.verify_demo --bundle data/build --public-zip .local/signs.zip

The second command is optional. Create .local first. It refuses to overwrite an archive. The script checks exact metadata digests, verifies each PNG against the pinned manifest and distinguishes the two sets of reference answers. Use the general validator for newly prepared crops. Keep the full bundles private.

| Archive | SHA-256 | References | Approved including references | Exported in each of V1 and V2 |
| --- | --- | ---: | ---: | ---: |
| LabelForge_Dataset.zip | fa3e4ae3e65f3644419dd08c9d04928a8b422a89b3af7682af38c30979eb000f | 0 | 359 | 359 |
| LabelForge_Reviewed.zip | 057f9b091c7e7bfa6190ef371627e0398bb6efd90aa334ca7b852c6ac57e91c9 | 40 | 363 | 323 |

Use the reviewed bundle for the demo. Its 40 judgments cover 11 classes and need independent review before any real evaluation. The ordinary bundle is a control. After the workflow seed, run [demo_checks.sql](../database/demo_checks.sql) in each database. Expect zero reference leaks, image 2 corrected, image 4 removed and image 400 added. The exports have equal counts despite different content.

Do not publish the team archives. The optional subset contains only the 400 numbered PNGs, images.csv, labels.csv and NOTICE.txt with source attribution and license. Its SHA-256 from either input is 1cc0f241af2840b918c400457e9a9b286d4f31ee4950e6fc8d53bf3f37bc5c65. It cannot reproduce the full workflow without private inputs. Check redistribution rights and review image contents before any public release.
