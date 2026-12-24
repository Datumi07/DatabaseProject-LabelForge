# Integrated schema rerun · 24 December 2026

The [runner](../run_benchmark.py) used the schema at 9b87512, the original seed 3030, 30 datasets, 150,000 cases and 15,000 open cases. See the [protocol](../README.md) for timings and configuration. These measurements cover the default queue without a search term. The joined query retains the original SQL to compare identical work. The API now uses an explicit ascending direction on each default sort key.

| Median time (ms) | Without review_queue | Original | Dataset first |
| --- | ---: | ---: | ---: |
| All 500 pending cases | 2.189 | 2.276 | 0.998 |
| First 50 | 1.484 | 1.705 | 0.335 |
| Reviewer listing | 9.920 | 40.741 | 8.091 |

The first page used a covering lookup and emitted 50 rows instead of 5,000. Both runs favored the dataset-first index over the original for every query. The joined listing took 14.476 ms with the dataset-first index and 12.098 ms without it in the [first run](../results/summary.csv). The ranking reversed here. Statistics, cache state and machine load can influence the result. The experiment does not isolate which factor changed.

[270 samples](samples.csv) · [Medians, p95 and ordered row digests](summary.csv) · [EXPLAIN ANALYZE](plans.txt)

![Query latency](latency.svg)

![Lookup rows](rows_read.svg)
