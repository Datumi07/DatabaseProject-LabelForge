# LabelForge verification plan

Run from the repository root with Python 3.10+, the [development dependencies](../../README.md#run-labelforge-locally) and Node 24. Use a disposable MySQL server. Integration tests create schemas and service accounts. Never supply production credentials.

| Command | Coverage |
| --- | --- |
| `python scripts/run_all_tests.py` | Offline validation, CSV and frontend tests. Ignores inherited MySQL and live-demo switches. |
| `python scripts/run_all_tests.py --full` | Adds database and HTTP integration tests and a production build. Set the [test credentials](../../README.md#full-suite) first and install frontend dependencies with pnpm. |
| `python scripts/run_all_tests.py --full --live .local/demo-accounts.md` | Also runs the read-only [web smoke test](../../frontend/README.md) against a freshly seeded, running API and Vite. Use LF_DEMO_PORT if needed. |

The runner continues after a failed stage and returns nonzero for any failure. Do not count skipped cases as passes. The live test does not drive a browser. Repeat it separately for Ordinary and Reviewed. Keep account files out of Git.

## Automated checks

A and D refer to functions in [test_api.py](../../tests/test_api.py) and [test_releases.py](../../tests/test_releases.py). Prefix each name below with `test_`.

| ID | Test | Expected result |
| --- | --- | --- |
| A01 | account_revocation_and_catalog_scope | Revocation removes access. Catalog changes respect project membership. |
| A02 | sole_manager_protection | The final active manager cannot be removed or disabled. |
| A03 | login_is_rate_limited | Five 401 responses followed by two 429 responses. |
| A04 | reviewer_cannot_reopen_own_annotation | HTTP 403 for reopening one's own work. |
| A05 | archived_publish_is_a_conflict | Archived publication returns HTTP 409. |
| A06 | trends_and_audit_actor | Trend counts and audit attribution match the fixture. |
| A07 | publisher_account_scope | Read user ID and active status. Deny email, hash, IV and administrator flag. |
| D01 | simultaneous_submissions | Two matching votes produce one revision. |
| D02 | submit_cancel_race | Exactly one action succeeds. State matches the winner. |
| D03 | competing_review_decisions | Two sessions of one reviewer choose different labels. Only the winning label and reason persist. |
| D04 | concurrent_publication | Concurrent releases receive distinct version numbers. |
| D05 | atomic_publication | A failed publication rolls back. |
| D06 | publish_compare_and_reexport | Earlier CSV bytes remain stable after changes. |

D03 was added after the original photo run. See [repeated checks](#repeated-concurrency-checks) for the current protocol.

## Manual evidence for the demo

1. Compare the effective [grants](grants-integrated.txt) on the intended schema. For a fresh publisher account confirm that SELECT on AppUser is limited to user_id and is_active. The archived grant output predates this change. Confirm the workflow account can call the six workflow procedures and the reporting role has no AppUser or ReferenceItem grant. Check other schemas separately.
2. Follow the [bundle checks](../../data/README.md) on separate fresh databases. Compare V1 and V2 with [demo_checks.sql](../../database/demo_checks.sql). Expect 359 rows each on Ordinary or 323 each on Reviewed, zero hidden items, and an unchanged V1 digest.
3. Use the Reviewed history seed 3030. Compare each of the six API arrays with its expected JSON. Check 1,800 first approvals per project and 150 and 141 corrections. Never add daily, monthly and annual totals together.
4. Reproduce the [benchmark](../../benchmark/README.md) separately. Check ordered digests before comparing times. See [both runs](../../benchmark/final/README.md) for the change in the joined query ranking.

Record the commit, MySQL version, fixture, commands, pass/fail/skip counts and observed deviations for each new run.

## Reconcile the report figures

Run `python scripts/check_report.py` to print both published timing tables and verify row counts and ordered result digests across index configurations and runs. Add `--history .local/trends` after generating the Reviewed seed 3030 JSON arrays. The script recalculates all 18 medians from 540 raw samples. It compares month and year totals with daily events, recomputes both window fields and checks the reported totals for each project. It checks recorded data only. It does not run MySQL or call the API.

## DDL verification

[ConstraintTests](../../tests/test_ddl.py) sends statements directly to [MySQL](../../database/schema.sql). The shared [fixture](../../tests/mysql_fixture.py) creates a temporary schema per class and a new dataset per test. With the test administrator configured, run `python -m unittest tests.test_ddl -v` from the project root. Without LF_TEST_HOST, all 16 cases skip.

| Cases | Target | Expected rejection |
| --- | --- | --- |
| 2 | Duplicate account email and project-scoped label with different capitalization | 1062, matching unique index |
| 2 | Out-of-range audit rate and dataset with nonexistent project | 3819 on the project check and 1452 on the project foreign key |
| 1 | Reuse a live slot or the same annotator in a second slot | Two 1062 failures followed by a valid second assignment |
| 4 | Cross-project annotation, second vote, cancellation after voting and vote after cancellation | 1062 for the duplicate primary key and 1644 for each trigger rejection |
| 1 | Explicit image number | 1644, then the next allocation still returns 2 |
| 2 | Duplicate version item and a revision belonging only to another image | 1062 on the primary key and 1452 referencing LabelRevision |
| 4 | Insert after sealing, update, delete and second seal | 1644 and the expected message. Original item or digest survives. |

The duplicate item and wrong-image tests use an **unsealed** version with one valid item. A sealed version would hit the insert trigger first and conceal the constraint being tested. The trigger cases check SQLSTATE 45000 and a specific message in addition to the error number.

## Repeated concurrency checks

Run `python scripts/run_all_tests.py --full --race-rounds 20` with the database variables set. Add `--live .local/demo-accounts.md` after starting the API and Vite. For unittest discovery alone the default is one trial. Set LF_RACE_ROUNDS to override it. The full runner defaults to 20.

Each trial creates a fresh dataset and synchronizes two independent connections at a barrier. D01 expects one approval. D02 permits either a successful vote or cancellation, with the corresponding workflow state. D03 checks the winning label and reason together. D04 requires version numbers 1 and 2. Deadlocks, timeouts and unrelated database errors fail the test. Four scenarios at 20 rounds produce 80 trials inside four test cases. This does not exhaust possible lock orderings.

## Evidence

- [Integrated checks](final-checks.md) separate the CI fixture and earlier photo runs. [Earlier checks](integration.md) used different fixtures.
- [Design coverage](../design.md#from-requirements-to-acceptance-checks) maps FR01–FR10 to tests and manual checks. The [report](../paper/report.pdf) summarizes the same boundaries.
- A07 checks publisher access on a fresh service account. An installation using a shared test account skips this case and cannot establish privilege separation. Review existing grants independently after an upgrade.
