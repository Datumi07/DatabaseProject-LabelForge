# Reproducing the submission

The [public color demo](../README.md#run-labelforge-locally) uses 12 samples. The report uses the separately supplied private teaching kit, LabelForge_Reproduction.zip. Keep it outside Git and away from annotators. It contains source labels and hidden answers. A new download can select different photos.

Install the dependencies in step 1 of the README. In PowerShell from the repository root, extract the archive to a new sibling directory. Use the directory containing ordinary, reviewed and trends.

```powershell
Expand-Archive "$HOME\Downloads\LabelForge_Reproduction.zip" ..\LF-inputs
$kit = (Resolve-Path ..\LF-inputs).Path
$py = ".venv\Scripts\python.exe"
& $py scripts/reproduce.py $kit
```

This offline check validates the pinned metadata and 400 PNGs per variant, the six history series and both benchmark runs. It does not start MySQL.

## Rebuild on an isolated local MySQL 8.4 server

Use port 3306 and a local administrator with schema and routine privileges. The commands prompt for the local password. Each load creates a new schema. Existing names fail safely. Use a new --prefix value for another run and adapt the database names below. Keep the administrator credentials out of the app process.

```powershell
& $py scripts/reproduce.py $kit --load ordinary
& $py scripts/reproduce.py $kit --load reviewed
& $py scripts/reproduce.py $kit --load history
```

| Schema | Check before editing |
|---|---|
| lfclass_ordinary_demo | 314/370 pairs agree, 359 approved, 11 open, 359 rows in each release |
| lfclass_reviewed_demo | 282/333 pairs agree, 363 approved including 40 references, 10 open, 323 rows in each release |
| lfclass_history_demo | Seed 3030, 10 datasets across two projects, 3,600 first approvals and 291 corrections excluding references |

For each photo schema run [demo_checks.sql](../database/demo_checks.sql) in Workbench. Only images 2, 4 and 400 differ. The workflow checks the original V1 bytes after V2. The history command compares regenerated JSON with all six supplied series.

## Present Reviewed

Use a fresh checkout on an isolated instance. Setup writes local configuration and may reset existing service account passwords. Only serve images via the authenticated API. Never expose the kit as a static directory.

```powershell
& $py -m backend.setup_dev --database lfclass_reviewed_demo --image-root "$kit\reviewed" --activate-demo-logins
```

Start the API and Vite using README step 3. Run the [full live checks](verification/test-plan.md) in a separate test shell before changing the data. Expect 52 Python cases and 18 web cases, with zero skips required for a complete run. The live check exercises HTTP through Vite. Use the [release checks](#verify-a-release) before making changes. To present Ordinary use its database name and image directory in a separate installation. Use the history screenshots for the three-year charts.

## Verify a release

Start MySQL, FastAPI and Vite using the [setup guide](../README.md#run-labelforge-locally). Use the reviewed 400-image demo for the numbers below. Check that the manager sees two releases. Run the [live test](../frontend/README.md#live-integration-test) before editing any records. Open the manager, reviewer and annotator sessions in separate browser contexts. Keep credentials and private answer sheets off the projector.

Select the demo schema in MySQL Workbench. Open [demo_checks.sql](../database/demo_checks.sql), check the dataset number and run it. Verify both releases exist before interpreting the comparison. The queries leave application records unchanged.

### Results on fresh databases

| Input | Approved | In review | In progress | Assigned | Vacant | V1 rows | V2 rows |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| No reference answers | 359 | 11 | 10 | 10 | 10 | 359 | 359 |
| 40 reference answers | 363 | 10 | 9 | 9 | 9 | 323 | 323 |

In the second run, all 40 reference images had approvals. They counted toward work completed, but the publisher excluded them. The 363 approvals therefore produced 323 exported rows. No reference appeared in either release.

| Image | V1 | V2 | Explanation |
| --- | --- | --- | --- |
| 2 | Automatic approval, revision 1 | Correction, revision 2 | A reviewer corrected an agreement. |
| 4 | Included | Absent | A correction was still open. The image remained in the database. |
| 400 | Absent | Included | Both votes arrived after V1. |

After publishing V2, the seed script exported V1 again and compared the complete bytes with the original. The check passed on both bundles. The [SQL comparison](../database/demo_checks.sql) independently returned the same three changes. In a separate browser exercise on the reviewed database, an annotator submitted a vote on image 8 and a reviewer resolved image 6. The manager published V3 with 324 rows and zero references. V1 and V2 retained 323 rows each.

On the public color fixture, dataset 1 changes image 1 and adds image 3. Use a disposable copy for writes. On Reviewed, save V1, publish the next version after a correction and download V1 again.

### Check the downloaded CSV

Save the first and second downloads as `v1-before.csv` and `v1-after.csv` in the same folder. From that folder run

```powershell
Get-FileHash .\v1-before.csv, .\v1-after.csv -Algorithm SHA256
```

Compare both hashes with the V1 digest in the second SQL result. Letter case in the hexadecimal display does not matter. Avoid opening and resaving the CSV in Excel before checking it.
