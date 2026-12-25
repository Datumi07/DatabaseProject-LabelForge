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

Start the API and Vite using README step 3. Run the [full live checks](test-plan.md) in a separate test shell before changing the data. Expect 35 Python cases and 18 web cases, with zero skips required for a complete run. The live check exercises HTTP through Vite. Rehearse the [UI walkthrough](demo.md) separately. To present Ordinary use its database name and image directory in a separate installation. Use the history screenshots for the three-year charts.
