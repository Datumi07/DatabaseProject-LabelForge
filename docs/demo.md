# LabelForge presentation and live demo

## Before presenting

Start MySQL, FastAPI and Vite using the [setup guide](../README.md#run-labelforge-locally). Use the reviewed 400-image demo for the numbers below. Check that the manager sees two releases. Run the [live test](../frontend/README.md#live-integration-test) before editing any records. Open the manager, reviewer and annotator sessions in separate browser contexts. Keep credentials and private answer sheets off the projector.

Select the demo schema in MySQL Workbench. Open [demo_checks.sql](../database/demo_checks.sql), check the dataset number and run it. Verify both releases exist before interpreting the comparison. The queries leave application records unchanged.

## Twelve-minute walkthrough

| Time | Presenter | Action and talking point |
| --- | --- | --- |
| 0:00–1:00 | Minh | Ask how two releases of 323 images differ. Identify image 2 (changed), 4 (removed) and 400 (added). Save V1 and its digest. |
| 1:00–2:30 | Tú | Trace Image → Assignment → Annotation and LabelRevision → VersionItem on the ERD. Explain the composite key and how the image lock serializes concurrent votes. |
| 2:30–4:00 | Khánh | In Labels create an unused rehearsal label, search for it, rename it, sort or filter, then delete it. Confirm 12 labels remain. Keep referenced labels unchanged. |
| 4:00–5:20 | Thắng | In a separate admin session show Accounts, the last manager safeguard and the audit history. On a disposable copy create a spare account and deactivate it. Show the resulting event without displaying credentials. |
| 5:20–6:50 | Khánh | Show the annotator draft and hidden peer vote. Switch to the reviewer session and open a non-reference dispute showing both votes. |
| 6:50–8:15 | Minh | On a disposable copy resolve that dispute with a reason and publish V3. One additional eligible image gives 324 rows if nothing else changed. Re-export V1 and compare its SHA-256 below. |
| 8:15–9:45 | Thắng | Show the saved pre-change dashboard and reference results. Explain 363 approvals minus 40 hidden tasks. Use the separate history fixture or saved chart for daily, monthly and yearly reporting. Each project has 1,800 first approvals. |
| 9:45–11:00 | Tú | Show the integrated first-page plan and 1.705 to 0.335 ms medians. Explain the equality prefix, ordered suffix and the mixed joined-query results against no index. |
| 11:00–12:00 | Minh | Compare V1 and V2 again. Explain the unchanged V1 bytes, simulated votes and how to reproduce both bundles. |

Use Reviewed throughout the live demo. The report's Ordinary screenshots have 359 rows per release and no references. Never switch the running database to the history fixture mid-demo. Keep a saved chart ready. Use a fresh disposable instance for writes and run the live test before creating extra accounts.

If using the original presentation database, leave it unchanged. Show the [recorded V3 result](report.md#results-on-fresh-databases) instead. If the photos are unavailable, use the color demo. In dataset 1, image 1 changes and image 3 is added.

### Check the downloaded CSV

Save the first and second downloads as `v1-before.csv` and `v1-after.csv` in the same folder. From that folder run

```powershell
Get-FileHash .\v1-before.csv, .\v1-after.csv -Algorithm SHA256
```

Compare both hashes with the V1 digest in the second SQL result. Letter case in the hexadecimal display does not matter. Avoid opening and resaving the CSV in Excel before checking it.

## Questions to rehearse

**What if both annotators choose the same wrong label?**  
A configurable fraction of agreements goes to audit. A reviewer can also reopen an existing approval. Both mechanisms can miss errors. Agreement measures consistency, while accuracy requires independently verified answers.

**Why keep cancelled assignments?**  
The original attempt records who received the work and why it changed. A generated marker lets a unique index restrict live slots while preserving cancelled attempts.

**What if both annotators submit at exactly the same time?**  
The procedure locks the same image row for both calls. The second call evaluates both votes after the first commits. The annotation primary key also blocks a second submission for one assignment.

**Why store exported label text when Label already has a name?**  
The catalog describes the current name. VersionItem records the text the manager released. Renaming a label must leave old CSV bytes unchanged.

**Why did image 4 disappear?**  
The correction case was open when the team published V2. Its existing decision still belongs to V1. A later approval can make the image eligible again.

**How does the queue index help MySQL?**
The queue index starts with `dataset_id, open_marker` and continues in queue order. Look for a covering lookup on both filters and check whether MySQL skipped a separate sort. The [report](report.md#review-queue-query) distinguishes the original benchmark from the updated plan.

**What does the database enforce on its own?**  
Keys, triggers and procedures enforce integrity, including slot uniqueness and independent resolution. FastAPI authenticates the actor and checks access. For example, the API protects the final active manager when membership changes.

**Can we claim the reported agreement rate reflects human performance?**  
No. The seed script deliberately introduces disagreements. We use these records to verify routing, calculations and publication.
