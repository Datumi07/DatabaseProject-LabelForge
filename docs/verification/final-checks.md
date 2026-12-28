# Integrated checks · 24 December 2026

The application at 9b87512 passed 34 MySQL and API tests and 18 frontend tests with the live demo enabled. After the admin and chart changes the production build and all 18 frontend tests passed again. The smoke test requests 400 distinct PNGs. Reuse the [test commands](test-plan.md) with fresh databases.

## Reviewed photo demo

The [reviewed bundle](../../data/README.md#check-the-teams-400-image-demo) has 400 images and 40 references. In the manager view, 282 of 333 eligible pairs agreed (84.7%). Each simulated annotator matched 40 of 40 reference answers. The 363 approved records include the 40 reference tasks. Each release contains 323 ordinary images. V1 still exports the same bytes after V2. Image 2 changed, image 4 was removed and image 400 was added.

## Three-year history

Run the [history seed](../../data/README.md#reproduce-36-months-of-analytics) with seed 3030 and the reviewed bundle. For both projects, compare the full arrays from GET /api/projects/{id}/analytics/trends?granularity=day|month|year against the six generated JSON files. All fields matched, including cumulative and preceding-period approvals.

| Project | Days with activity | Months | Years | First approvals | Corrections |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 632 | 36 | 3 | 1,800 | 150 |
| 2 | 639 | 36 | 3 | 1,800 | 141 |

The counts exclude 400 reference approvals across ten datasets. The older result of 1,270 project-days and 280 corrections used different reference positions in a synthetic fixture. Keep it separate from the reviewed bundle.

## Browser and database checks

- Chromium displayed reference accuracy in the reviewed workspace at 1366×768 and 1920×1080. The history workspace loaded annual, daily and monthly data. The initial monthly range covers the full 36 months.
- On Accounts, search for history 2, select project 2, then search for a missing name. No role selector should target a different project. Reset restores project 2. Sorting by descending name places project 2 first.
- [SHOW GRANTS excerpt](grants-integrated.txt) lists only the reviewed schema for three local service accounts and the reporting role after running database/workflow_role.sql. Check all scopes separately when reusing an instance.
- On MySQL 8.4.13, creating a hash-partitioned InnoDB test table referencing Dataset failed with error 1506. The project keeps its foreign keys and uses [indexed queries](../../benchmark/final/README.md).
