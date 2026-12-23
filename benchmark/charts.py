"""Render comparable panels from a benchmark output directory."""

import csv
import re
import sys
from pathlib import Path

INDEXES = ("baseline", "original", "candidate")
LABELS = {
    "queue": "All open cases",
    "first50": "First 50 cases",
    "joined": "Reviewer query",
}


def draw(path, title, panels, latency):
    height = 102 + 146 * len(panels)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="780" height="{height}" viewBox="0 0 780 {height}" font-family="Arial,sans-serif" fill="#142f43">',
        '<rect width="100%" height="100%" fill="#f8fafc"/>',
    ]

    def label(x, y, value, size=15):
        parts.append(f'<text x="{x}" y="{y}" font-size="{size}">{value}</text>')

    label(24, 34, title, 23)
    label(
        24,
        60,
        "Each panel has its own scale. "
        + (
            "Dark bar = median. Light bar = p95. Values in ms."
            if latency
            else "Rows emitted by the ReviewCase lookup, one loop."
        ),
    )
    for j, (query, values) in enumerate(panels.items()):
        top = 98 + 146 * j
        label(24, top, LABELS[query], 18)
        scale = 430 / max(v[1] for v in values)
        for i, (name, (lo, hi)) in enumerate(zip(INDEXES, values, strict=True)):
            y = top + 30 + i * 32
            label(24, y, name.capitalize())
            for val, color in [
                (hi, "#bdd7e4"),
                (lo, "#00816e" if i == 2 else "#34618a"),
            ]:
                parts.append(
                    f'<rect x="134" y="{y-14}" width="{scale*val:.2f}" height="18" fill="{color}"/>'
                )
            label(586, y, f"{lo:.3f} / {hi:.3f}" if latency else f"{lo:,}")
    path.write_text("\n".join(parts + ["</svg>"]), encoding="utf8")


def main(folder):
    with (folder / "summary.csv").open(newline="") as f:
        times = {
            (r["index"], r["query"]): (float(r["median_ms"]), float(r["p95_ms"]))
            for r in csv.DictReader(f)
        }
    draw(
        folder / "latency.svg",
        "Review queue latency",
        {q: [times[i, q] for i in INDEXES] for q in LABELS},
        True,
    )
    plans = (folder / "plans.txt").read_text(encoding="utf8")
    counts = {}
    for i, q, plan in re.findall(r"\n (\w+) (\w+) *\n(.*?)(?=\n\n|\Z)", plans, re.S):
        match = re.search(
            r"lookup on ReviewCase .*actual time=.* rows=(\d+) loops=1\)", plan
        )
        if match:
            n = int(match[1])
            counts[i, q] = (n, n)
    if all((i, q) in counts for i in INDEXES for q in ("queue", "first50")):
        draw(
            folder / "rows_read.svg",
            "Rows from the index before filtering or sorting",
            {q: [counts[i, q] for i in INDEXES] for q in ("queue", "first50")},
            False,
        )
    else:
        print("Plan shape changed. Inspect plans.txt manually for lookup rows.")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
