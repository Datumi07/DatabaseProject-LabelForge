"""Run with python -m benchmark.run_benchmark from the repository root."""

import argparse
import csv
import hashlib
import math
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from .generate_data import connect, create, populate

INDEXES = {
    "baseline": None,
    "original": "open_marker,opened_at,dataset_id,image_no",
    "candidate": "dataset_id,open_marker,opened_at,image_no,case_no",
}


def measure(db, opts):
    d = opts.datasets // 2 or 1
    params = [(d,), (d,), (d, 1, None, None, 0, 4, 4)]
    sql = (
        Path(__file__)
        .with_name("queries.sql")
        .read_text()
        .strip()
        .rstrip(";")
        .split(";")
    )
    queries = list(zip(("queue", "first50", "joined"), sql, params, strict=True))
    expected = {}
    with db.cursor() as c, (opts.out / "plans.txt").open("w", encoding="utf8") as log, (
        opts.out / "samples.csv"
    ).open("w", newline="") as raw, (opts.out / "summary.csv").open(
        "w", newline=""
    ) as summary:
        c.execute("SELECT VERSION()")
        print(
            "MySQL",
            c.fetchone()[0],
            "dataset",
            d,
            "rows per dataset",
            opts.size,
            "datasets",
            opts.datasets,
            "seed",
            opts.seed,
            "warmups",
            opts.warmups,
            "runs",
            opts.runs,
            file=log,
        )
        samples, table = csv.writer(raw), csv.writer(summary)
        samples.writerow(["index", "query", "run", "ms"])
        table.writerow(
            ["index", "query", "rows_returned", "median_ms", "p95_ms", "result_sha256"]
        )
        for index, columns in INDEXES.items():
            if index != "original":
                c.execute("ALTER TABLE ReviewCase DROP INDEX review_queue")
            if columns:
                c.execute(f"CREATE INDEX review_queue ON ReviewCase ({columns})")
            c.execute(
                "ANALYZE TABLE ReviewCase,Assignment,Annotation,LabelRevision,Image"
            )
            c.fetchall()
            for label, query, args in queries:
                times = []
                for i in range(-opts.warmups, opts.runs):
                    start = perf_counter_ns()
                    c.execute(query, args)
                    records = c.fetchall()
                    ms = (perf_counter_ns() - start) / 1e6
                    count = opts.size // 10
                    if len(records) != (
                        min(count, 50) if label == "first50" else count
                    ):
                        raise RuntimeError(f"Unexpected result size for {label}")
                    if records != expected.setdefault(label, records):
                        raise RuntimeError(f"Result mismatch for {label} on {index}")
                    if i >= 0:
                        times.append(ms)
                        samples.writerow([index, label, i + 1, round(ms, 6)])
                digest = hashlib.sha256(repr(records).encode()).hexdigest()
                table.writerow(
                    [
                        index,
                        label,
                        len(records),
                        round(median(times), 5),
                        round(sorted(times)[math.ceil(0.95 * len(times)) - 1], 5),
                        digest,
                    ]
                )
                c.execute("EXPLAIN ANALYZE " + query, args)
                print("\n", index, label, "\n", c.fetchone()[0], file=log)
                c.fetchall()
                print(
                    index,
                    label,
                    len(records),
                    "rows, median",
                    round(median(times), 3),
                    "ms",
                )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key, value in dict(
        datasets=30, size=5000, seed=3030, warmups=5, runs=30
    ).items():
        parser.add_argument("--" + key, type=int, default=value)
    parser.add_argument("--out", type=Path, default=Path("benchmark/local"))
    opts = parser.parse_args()
    if (
        opts.datasets < 1
        or opts.size < 10
        or opts.size % 10
        or opts.runs < 1
        or opts.warmups < 0
    ):
        parser.error(
            "Use positive sizes, a multiple of 10 per dataset and non-negative warmups"
        )
    opts.out.mkdir(parents=True, exist_ok=False)
    with connect() as db:
        name = create(db)
        print("Temporary schema", name, flush=True)
        try:
            populate(db, name, opts.datasets, opts.size, opts.seed)
            measure(db, opts)
        finally:
            db.rollback()
            with db.cursor() as c:
                c.execute(f"DROP DATABASE `{name}`")


if __name__ == "__main__":
    main()
