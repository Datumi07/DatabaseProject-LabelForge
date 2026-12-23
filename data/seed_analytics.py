"""Build dated analytics fixtures in a fresh, isolated *_history_demo database."""

import argparse
import os
import json
import random
import re
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

import mysql.connector

from data.preparation.validate import rows
from data.verify_demo import verify as verify_bundle

ROOT = Path(__file__).resolve().parents[1]


def event_dates(rng, index):
    # Every month has an activity day. Leave gaps for sparse-period checks.
    month = index if index < 36 else rng.randrange(36)
    start = datetime(
        2024 + month // 12,
        month % 12 + 1,
        rng.randint(1, 18),
        9,
        rng.randrange(60),
        rng.randrange(60),
    )
    return start, start + timedelta(days=rng.randint(1, 4))


def load(cur, root, seed):
    images = list(
        rows(root / "images.csv", "dataset_id image_no file_path file_sha256")
    )
    names = {
        k: name
        for k, _, name, _ in rows(
            root / "labels.csv", "label_id project_id label_name is_active"
        )
    }
    answers = {
        (d, n): k
        for d, n, k, _, _, _ in rows(
            root / "private/source.csv",
            "dataset_id image_no proposed_label_id label_name file box_line",
        )
    }
    refs = {
        (d, n): k
        for d, n, k in rows(
            root / "private/reference_items.csv",
            "dataset_id image_no verified_label_id",
        )
    }
    if (len(images), len(names), len(refs)) != (400, 12, 40):
        raise ValueError("Use the reviewed 400-image bundle with 40 references")
    rng = random.Random(seed)
    users = []
    for name in ("manager", "alice", "bao", "reviewer"):
        cur.execute(
            "INSERT INTO AppUser(email,password_hash) VALUES(%s,'!')",
            (name + "@example.invalid",),
        )
        users.append(cur.lastrowid)
    manager, alice, bao, reviewer = users
    expected = Counter()
    for p in range(1, 3):
        cur.execute(
            "INSERT INTO Project(name,audit_rate) VALUES(%s,0)",
            (f"Simulated history {p}",),
        )
        project = cur.lastrowid
        for user, role in zip(users, ("MANAGER", "ANNOTATOR", "ANNOTATOR", "REVIEWER")):
            cur.execute(
                "INSERT INTO ProjectMember(project_id,user_id,project_role) VALUES(%s,%s,%s)",
                (project, user, role),
            )
        labels = {}
        for key, name in names.items():
            cur.execute(
                "INSERT INTO Label(project_id,label_name) VALUES(%s,%s)",
                (project, name),
            )
            labels[key] = cur.lastrowid
        for batch in range(1, 6):
            cur.execute(
                "INSERT INTO Dataset(project_id,name) VALUES(%s,%s)",
                (project, f"Batch {batch}"),
            )
            dataset = cur.lastrowid
            regular = 0
            for d, n, path, digest in images:
                key = (d, n)
                reference = key in refs
                target = labels[refs[key] if reference else answers[key]]
                start, corrected = event_dates(rng, regular)
                regular += int(not reference)
                correction = not reference and rng.random() < 0.08
                vote = (
                    next(v for v in labels.values() if v != target)
                    if correction
                    else target
                )
                cur.execute(
                    "INSERT INTO Image(dataset_id,file_path,file_sha256) VALUES(%s,%s,%s)",
                    (dataset, path, bytes.fromhex(digest)),
                )
                cur.execute(
                    "SELECT last_image_no FROM Dataset WHERE dataset_id=%s", (dataset,)
                )
                image = cur.fetchone()[0]
                if reference:
                    cur.execute(
                        "INSERT INTO ReferenceItem(dataset_id,image_no,verified_label_id) VALUES(%s,%s,%s)",
                        (dataset, image, target),
                    )
                for slot, actor in enumerate((alice, bao), 1):
                    cur.execute(
                        """INSERT INTO Assignment
                        (dataset_id,image_no,slot_no,annotator_id,assigned_by,assigned_at)
                        VALUES(%s,%s,%s,%s,%s,%s)""",
                        (dataset, image, slot, actor, manager, start),
                    )
                    cur.execute(
                        "INSERT INTO Annotation(assignment_id,label_id,submitted_at) VALUES(%s,%s,%s)",
                        (cur.lastrowid, vote, start + timedelta(minutes=slot)),
                    )
                approved = start + timedelta(minutes=3)
                cur.execute(
                    """INSERT INTO LabelRevision(dataset_id,image_no,label_id,approved_at)
                               VALUES(%s,%s,%s,%s)""",
                    (dataset, image, vote, approved),
                )
                if not reference:
                    expected[project, approved.date(), 1] += 1
                if correction:
                    cur.execute(
                        """INSERT INTO ReviewCase(dataset_id,image_no,case_type,opened_at)
                                   VALUES(%s,%s,'CORRECTION',%s)""",
                        (dataset, image, corrected),
                    )
                    resolved = corrected + timedelta(minutes=5)
                    cur.execute(
                        """UPDATE ReviewCase SET reviewer_id=%s,resolved_at=%s,
                                   decision_reason='Simulated correction' WHERE dataset_id=%s
                                   AND image_no=%s AND case_no=1""",
                        (reviewer, resolved, dataset, image),
                    )
                    cur.execute(
                        """INSERT INTO LabelRevision(dataset_id,image_no,label_id,case_no,approved_at)
                                   VALUES(%s,%s,%s,1,%s)""",
                        (dataset, image, target, resolved),
                    )
                    expected[project, resolved.date(), 2] += 1
    return expected


def verify(cur, expected):
    results = {}
    cur.execute(
        """SELECT COUNT(*) FROM information_schema.views WHERE table_schema=DATABASE()
                   AND table_name='DailyProjectApproval'"""
    )
    view = bool(cur.fetchone()[0])
    source = (
        "DailyProjectApproval"
        if view
        else """(
        SELECT d.project_id,DATE(r.approved_at) activity_date,
               SUM(r.revision_no=1) initial_approvals,SUM(r.revision_no>1) corrections
        FROM LabelRevision r JOIN Dataset d USING(dataset_id)
        LEFT JOIN ReferenceItem ref USING(dataset_id,image_no)
        WHERE ref.image_no IS NULL GROUP BY d.project_id,DATE(r.approved_at)
    ) daily"""
    )
    print("Verifying", "DailyProjectApproval" if view else "base tables (view pending)")
    cur.execute(
        "SELECT project_id,activity_date,initial_approvals,corrections FROM " + source
    )
    actual = Counter()
    for project, date, initial, fixes in cur.fetchall():
        actual[project, date, 1] += int(initial)
        actual[project, date, 2] += int(fixes)
    if actual != expected:
        raise ValueError("Daily activity differs from generated events")
    for fmt in ("%Y-%m-%d", "%Y-%m", "%Y"):
        cur.execute(f"""WITH totals AS (
            SELECT project_id,DATE_FORMAT(activity_date,'{fmt}') period_key,
                   SUM(initial_approvals) initial_count,SUM(corrections) fixes
            FROM {source} GROUP BY project_id,period_key)
            SELECT project_id,period_key,initial_count,fixes,
                   SUM(initial_count) OVER w,LAG(initial_count) OVER w
            FROM totals WINDOW w AS (PARTITION BY project_id ORDER BY period_key)
            ORDER BY project_id,period_key""")
        totals = Counter()
        for (project, date, kind), count in expected.items():
            totals[project, date.strftime(fmt), kind] += count
        wanted = []
        for project in sorted({p for p, _, _ in totals}):
            periods = sorted({k for p, k, _ in totals if p == project})
            cumulative, previous = 0, None
            for key in periods:
                count = totals[project, key, 1]
                cumulative += count
                wanted.append(
                    (project, key, count, totals[project, key, 2], cumulative, previous)
                )
                previous = count
            if cumulative != 1800 or (fmt == "%Y-%m" and len(periods) != 36):
                raise ValueError("Incomplete history")
        if cur.fetchall() != wanted:
            raise ValueError("Incorrect period totals or window results")
        unit = {"%Y-%m-%d": "day", "%Y-%m": "month", "%Y": "year"}[fmt]
        for project, key, count, fixes, cumulative, previous in wanted:
            results.setdefault((project, unit), []).append(
                dict(
                    period=key,
                    initial_approvals=count,
                    corrections=fixes,
                    cumulative_approvals=cumulative,
                    previous_approvals=previous,
                )
            )
        print(fmt, len(wanted), "project-period rows verified")
    print(
        "Initial approvals 3600, excluded references 400, corrections",
        sum(v for (_, _, k), v in expected.items() if k == 2),
    )

    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True)
    parser.add_argument("--bundle", type=Path, default=Path("data/build"))
    parser.add_argument("--seed", type=int, default=3030)
    parser.add_argument(
        "--expected", type=Path, help="New directory for expected API responses"
    )
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_]+_history_demo", args.database):
        parser.error("Choose a new database ending in _history_demo")
    with mysql.connector.connect(
        user=os.environ["LF_DB_USER"],
        password=os.getenv("LF_DB_PASSWORD", ""),
        host=os.getenv("LF_DB_HOST", "127.0.0.1"),
        port=int(os.getenv("LF_DB_PORT", 3306)),
        autocommit=True,
        time_zone="+00:00",
        charset="utf8mb4",
    ) as db, db.cursor() as cur:
        verify_bundle(args.bundle, "reviewed")
        if args.expected:
            args.expected.mkdir(parents=True, exist_ok=False)
        cur.execute(f"CREATE DATABASE `{args.database}` CHARACTER SET utf8mb4")
        db.database = args.database
        cur.execute((ROOT / "database/schema.sql").read_text(encoding="utf-8"))
        while cur.nextset():
            pass
        db.start_transaction()
        try:
            results = verify(cur, load(cur, args.bundle, args.seed))
            if args.expected:
                for (project, unit), result in results.items():
                    (args.expected / f"project-{project}-{unit}.json").write_text(
                        json.dumps(result, indent=2) + "\n", encoding="utf8"
                    )
            db.commit()
        except BaseException:
            db.rollback()
            raise


if __name__ == "__main__":
    main()
