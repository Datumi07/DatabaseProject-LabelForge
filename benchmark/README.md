# Review queue benchmark

Run from the repository root with Python 3.10+, data/requirements.txt and a disposable local MySQL 8.4 instance. Set LF_TEST_USER and LF_TEST_PASSWORD for a user allowed to create and drop test schemas. LF_TEST_HOST and LF_TEST_PORT default to 127.0.0.1 and 3306.

    python -m benchmark.run_benchmark --out benchmark/local
    python -m benchmark.charts benchmark/local

Choose a new output directory on each run. The runner creates a random lf_bench_* database, loads the table section of database/schema.sql with keys and checks, then drops only its own schema on exit. No application triggers, images, accounts from the demo or workflow procedures are needed. The experiment measures reads only. For a quick check use --datasets 2 --size 100 --runs 2 --warmups 1.

## Experiment

The recorded run used MySQL 8.4.13 and the table definitions at 3a10cb1. Seed 3030 creates 30 datasets with 5,000 disputes each, two submissions per image and 135,000 resolved cases with revisions. Exactly 10% remain open in each dataset. The same records stay in place throughout.

| Configuration | Columns of review_queue |
| --- | --- |
| Baseline | Index absent. Primary, unique and other indexes retained. |
| Original | open_marker, opened_at, dataset_id, image_no |
| Candidate | dataset_id, open_marker, opened_at, image_no, case_no |

The runner refreshes statistics after each change. MySQL chooses the access path without index hints. [Queries](queries.sql) request dataset 15 in queue order, the first 50 entries, then the joined review listing for reviewer 4 with no image filter. Each configuration runs in that order with five warmups and 30 measured repetitions per query. Time includes client execution and fetching every row over loopback. All ordered rows must match across runs. The p95 uses the nearest rank. EXPLAIN ANALYZE runs separately.

[Raw samples](results/samples.csv) · [Summary and result hashes](results/summary.csv) · [Nine execution plans](results/plans.txt)

![Median and p95 by query](results/latency.svg)

![Lookup rows in the two single-table queries](results/rows_read.svg)

## Interpretation

The original single-table plans read 5,000 primary-key rows and sort the open cases. The candidate uses a covering lookup in order and returns 500 or 50 rows directly. The chart counts rows emitted by that operator. It does not measure physical disk reads.

The joined query has a different result. The original configuration starts from assignments and performs 5,000 lookups on the case table. The candidate starts from 500 open cases and reduces median time from 47.49 to 14.48 ms. Baseline is fastest here at 12.10 ms. The optimizer did not select the original review_queue in these plans. Changes to estimates and join order matter. This single fixed-order run cannot establish a general speedup or predict API latency. Repeat after integration if filters, schema or query text change.
