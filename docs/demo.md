# LabelForge presentation and live demo

## Before presenting

Start MySQL, FastAPI and Vite using the [setup guide](../README.md#run-labelforge-locally). Use the reviewed 400-image demo for the numbers below. Check that the manager sees two releases. Run the [live test](../frontend/README.md#live-integration-test) before editing any records. Open the manager, reviewer and annotator sessions in separate browser contexts. Keep credentials and private answer sheets off the projector.

Select the demo schema in MySQL Workbench. Open [demo_checks.sql](../database/demo_checks.sql), check the dataset number and run it. Verify both releases exist before interpreting the comparison. The queries leave application records unchanged.

## Five-minute walkthrough

| Time | Presenter | Action and talking point |
| --- | --- | --- |
| 0:00–0:40 | Minh | Open **Compare versions**. Ask how two releases with 323 images each can differ. Point to images 2, 4 and 400. |
| 0:40–1:30 | Tú | Show the [ERD](erd-and-relational-schema.md#1-entity-relationships). Trace one image through Assignment, Annotation, LabelRevision and VersionItem. Explain why the dataset ID belongs in the image key. |
| 1:30–2:25 | Khánh | Open the annotator queue. Pick a label, move to another image, then return to show the draft. Show that the peer answer stays hidden. Switch to the reviewer view to show both votes. |
| 2:25–3:25 | Thắng | Show the manager dashboard and the first SQL result. Explain how the 40 reference tasks account for the difference between 363 approved images and 323 released images. Point out the API role check and image lock. |
| 3:25–4:30 | Minh | On a disposable copy, resolve an open ordinary dispute with a reason. Refresh the manager workspace, publish V3 and compare V2 with V3. Expect one additional row if no other work changed. |
| 4:30–5:00 | Minh | Run the SQL again. Check zero references in V3. Download V1 again and compare its digest with the one recorded before the correction. |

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
