# Integrated checks

## 28 December 2026 · MySQL 8.0.46

[GitHub Actions run 52254821844](https://github.com/Datumi07/DatabaseProject-LabelForge/actions/runs/52254821844/job/161594333540) checked [133cc70](https://github.com/Datumi07/DatabaseProject-LabelForge/commit/133cc708b121585755209b668b9ddce069415db5) on Ubuntu 24.04 with Python 3.12, Node 24 and a disposable MySQL instance. The [retained log excerpt](ci-133cc70.txt) includes every Python case, the four trial counts, publisher probes, Node totals and production build result.

| Suite | Passed | Failed | Skipped |
| --- | ---: | ---: | ---: |
| [API and input validation](../../tests/test_api.py) | 16 | 0 | 0 |
| [Direct SQL](../../tests/test_ddl.py) | 16 | 0 | 0 |
| [CSV, releases and workflows](../../tests/test_releases.py) | 20 | 0 | 0 |
| [Web, including live HTTP through Vite](../../frontend/tests/) | 18 | 0 | 0 |
| **Total** | **70** | **0** | **0** |

The runner validated the saved benchmark samples and built the production frontend. It used the public color fixture, FastAPI and Vite. It did not load the private 400-photo bundles, drive a browser or rerun the historical performance benchmark. For the original photo results see the dated section below.

### Concurrency

D01–D04 passed 20 trials each, using new datasets and independent connections. The 80 trials count as four tests above. The run did not measure the frequency of each possible winning session or exhaust all schedules.

### Publisher scope

A07 connected with a fresh publisher account. A zero-row projection of user_id and is_active succeeded. MySQL rejected email, password_hash, password_iv and is_admin individually with error 1143. The [log](ci-133cc70.txt) records those outcomes without reading credential values. This supersedes the older AppUser access evidence for fresh accounts only. For existing installations check the effective grants for each account and host as described in the [backend guide](../../backend/README.md).

### Reproduction

Follow the [local setup](../../README.md#run-labelforge-locally) with the color demo, then configure the [test environment](../../README.md#full-suite) in a separate shell. With both servers running, use the same command as the [workflow](../../.github/workflows/integrated.yml).

```sh
python scripts/run_all_tests.py --full --live .local/demo-accounts.md
```

The [25 December run](https://github.com/Datumi07/DatabaseProject-LabelForge/actions/runs/51744886635) passed 35 Python and 18 web cases including D03. The December 28 suite adds 16 direct SQL cases and A07. Do not combine pass counts across runs.

## 24 December 2026 · Reviewed photo fixture

The application at 9b87512 passed 34 MySQL and API tests and 18 frontend tests with the live demo enabled. After the admin and chart changes the production build and all 18 frontend tests passed again. The smoke test requests 400 distinct PNGs. Reuse the [test commands](test-plan.md) with fresh databases.

### Reviewed photo demo

The [reviewed bundle](../../data/README.md#check-the-teams-400-image-demo) has 400 images and 40 references. In the manager view, 282 of 333 eligible pairs agreed (84.7%). Each simulated annotator matched 40 of 40 reference answers. The 363 approved records include the 40 reference tasks. Each release contains 323 ordinary images. V1 still exports the same bytes after V2. Image 2 changed, image 4 was removed and image 400 was added.

### Three-year history

Run the [history seed](../../data/README.md#reproduce-36-months-of-analytics) with seed 3030 and the reviewed bundle. For both projects, compare the full arrays from GET /api/projects/{id}/analytics/trends?granularity=day|month|year against the six generated JSON files. All fields matched, including cumulative and preceding-period approvals.

| Project | Days with activity | Months | Years | First approvals | Corrections |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 632 | 36 | 3 | 1,800 | 150 |
| 2 | 639 | 36 | 3 | 1,800 | 141 |

The counts exclude 400 reference approvals across ten datasets. The older result of 1,270 project-days and 280 corrections used different reference positions in a synthetic fixture. Keep it separate from the reviewed bundle.

### Browser and database checks

- Chromium displayed reference accuracy in the reviewed workspace at 1366×768 and 1920×1080. The history workspace loaded annual, daily and monthly data. The initial monthly range covers the full 36 months.
- On Accounts, search for history 2, select project 2, then search for a missing name. No role selector should target a different project. Reset restores project 2. Sorting by descending name places project 2 first.
- [SHOW GRANTS excerpt](grants-integrated.txt) lists only the reviewed schema for three local service accounts and the reporting role after running database/workflow_role.sql. Check all scopes separately when reusing an instance.
- On MySQL 8.4.13, creating a hash-partitioned InnoDB test table referencing Dataset failed with error 1506. The project keeps its foreign keys and uses [indexed queries](../../benchmark/final/README.md).
