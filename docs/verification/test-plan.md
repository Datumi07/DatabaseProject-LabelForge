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
| D01 | simultaneous_submissions | Two matching votes produce one revision. |
| D02 | submit_cancel_race | Exactly one action succeeds. State matches the winner. |
| D03 | competing_review_decisions | Two sessions of one reviewer choose different labels. Only the winning label and reason persist. |
| D04 | concurrent_publication | Concurrent releases receive distinct version numbers. |
| D05 | atomic_publication | A failed publication rolls back. |
| D06 | publish_compare_and_reexport | Earlier CSV bytes remain stable after changes. |

For D03 repeat with a fresh schema to observe different lock orderings. A deadlock or unexpected database error must fail the test. This case was added after the [recorded integrated run](final-checks.md) and is outside its 34-test total.

## Manual evidence for the demo

1. Compare the effective [grants](grants-integrated.txt) on the intended schema. For a fresh publisher account confirm that SELECT on AppUser is limited to user_id and is_active. The archived grant output predates this change. Confirm the workflow account can call the six workflow procedures and the reporting role has no AppUser or ReferenceItem grant. Check other schemas separately.
2. Follow the [bundle checks](../../data/README.md) on separate fresh databases. Compare V1 and V2 with [demo_checks.sql](../../database/demo_checks.sql). Expect 359 rows each on Ordinary or 323 each on Reviewed, zero hidden items, and an unchanged V1 digest.
3. Use the Reviewed history seed 3030. Compare each of the six API arrays with its expected JSON. Check 1,800 first approvals per project and 150 and 141 corrections. Never add daily, monthly and annual totals together.
4. Reproduce the [benchmark](../../benchmark/README.md) separately. Check ordered digests before comparing times. See [both runs](../../benchmark/final/README.md) for the change in the joined query ranking.

Record the commit, MySQL version, fixture, commands, pass/fail/skip counts and observed deviations for each new run.

## Reconcile the report figures

Run `python scripts/check_report.py` to print both published timing tables and verify row counts and ordered result digests across index configurations and runs. Add `--history .local/trends` after generating the Reviewed seed 3030 JSON arrays. The script recalculates all 18 medians from 540 raw samples. It compares month and year totals with daily events, recomputes both window fields and checks the reported totals for each project. It checks recorded data only. It does not run MySQL or call the API.

## DDL verification

Use [schema.sql](../../database/schema.sql) and [the database tests](../../tests/test_releases.py) together. For negative tests start with a valid control row, vary only the indicated field, then inspect both the failure and the remaining data. An unrelated SQL exception does not establish that the intended rule fired.

| Operation | Expected enforcement | Evidence to inspect |
| --- | --- | --- |
| Submit a label from another project | annotation_validate calls require_project_label | `test_cross_project_annotation` checks the active-label message. |
| Submit a cancelled assignment | annotation_validate requires a live assignment | `test_reassignment_and_dispute` checks the live-assignment message. |
| Supply an image number explicitly | allocate_image_no rejects a caller-selected number | `test_local_number_survives_deletion` checks the message and the next allocated ID. |
| Insert into a sealed version | item_insert requires an unsealed header | D06 checks byte-identical re-export and the rejection. |
| Delete a released item | versionitem_no_delete forbids deletion | D06 checks that deletion fails. |
| Link a version item to a revision found only on another image | Composite foreign key rejects the tuple | Manual isolation check below. |
| Insert a second item for one image in an unsealed release | VersionItem primary key rejects the duplicate | Manual isolation check below. |

For the last two cases use a disposable schema and a transaction with an unsealed header. First insert a valid item. Retry the same key to isolate duplicate-key error 1062. For the foreign key case, choose a different image with no item in that version and a revision number that exists only on the first image. Expect error 1452 on the revision foreign key. Confirm that the first item is still the only item and roll back. A sealed header would exercise the trigger before either constraint. These two checks are proposed manual cases, outside the reported pass counts.

## Evidence and remaining work

- [Integrated checks](final-checks.md) record 34 Python and 18 web passes at 9b87512. [Earlier checks](integration.md) used different fixtures. Do not combine their totals.
- [Design coverage](../design.md#from-requirements-to-acceptance-checks) maps FR01–FR10 to tests and manual checks. The [report](../paper/report.pdf) summarizes the same boundaries.
- For the next live run record the commit, server version, fixture, command, passed, failed and skipped counts separately. Capture the effective publisher grants on a fresh instance and repeat D01–D04 with independent connections. Record attempts and unexpected errors separately from the number of distinct tests.
