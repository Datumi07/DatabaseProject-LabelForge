# Integration checks

These observations use the application and MySQL DDL at 3a10cb1, before the next schema and API changes. Repeat on the merged revision with new databases. The setup command skips DDL on existing tables.

| Check | How to repeat | Observed on MySQL 8.4.13 |
| --- | --- | --- |
| Team inputs | [Verify and seed](../data/README.md#check-the-teams-400-image-demo) both variants separately | 400 distinct PNGs, 12 labels, 0 or 40 references |
| Workflow and versions | Run [demo_checks.sql](../database/demo_checks.sql) before editing the demo | V1 and V2 have 359 rows each for ordinary, 323 each for reviewed. No references exported. V1 re-export unchanged. |
| Database and API | [Configure LF_TEST_HOST and test credentials](../README.md#run-the-release-tests), then run `python -m unittest discover -s tests -v` | 22 passed with MySQL enabled |
| Web | Build with pnpm build. Start Vite and the API, set LF_DEMO_ACCOUNTS to the generated credentials path and run pnpm test from frontend for each variant. | Build passed. 13 passed per variant including the live read-only smoke test. No visual browser checks. |
| Analytics | [Seed a separate history database](../data/README.md#reproduce-36-months-of-analytics) | Base tables matched 1,271 project-days, 72 project-months and 6 project-years. |
| Service users | Capture grants after setup using [the SQL below](#service-accounts) | [Selected schema grants](grants-before-integration.txt) |

## Service accounts

Use a local database administrator. Match the host to the account created by setup. The saved excerpt contains only grants for reviewed_demo on 127.0.0.1. Check the full output for global and other database privileges. In this run, using the same server for both demos left the same users with grants on both schemas. Use separate disposable instances for isolated privilege tests.

```sql
SHOW GRANTS FOR 'lf_db'@'127.0.0.1';
SHOW GRANTS FOR 'lf_workflow_api'@'127.0.0.1';
SHOW GRANTS FOR 'lf_publisher'@'127.0.0.1';
```

The workflow account has six procedure grants in this schema. The publisher can add version items and update the seal fields. The current application account can insert email and password_hash. Recheck the password_iv grant, reporting view, and restricted read-only role after the security changes.

## After integration

- Regenerate the design snapshot. The builder checks table and non-generated column names. Manually compare types, nullability, indexes, foreign keys and triggers.
- Repeat the history test and require the DailyProjectApproval path. Compare the three API granularities for each project with the six generated JSON files. Check missing dates and the first previous value in the UI.
- Repeat the two demo seeds with the updated login setup. Verify allowed and denied permissions, audit actors and the absence of password material in logs.
- Review the search and sort parameters in [the benchmark SQL](../benchmark/queries.sql) against the merged reviews endpoint before running a new measurement.
