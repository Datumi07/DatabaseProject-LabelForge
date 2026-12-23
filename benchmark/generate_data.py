"""Create an isolated read benchmark from the project's table DDL."""

import os
from pathlib import Path
from uuid import uuid4

import mysql.connector

ROOT = Path(__file__).resolve().parents[1]


def connect():
    return mysql.connector.connect(
        user=os.environ["LF_TEST_USER"],
        password=os.getenv("LF_TEST_PASSWORD", ""),
        host=os.getenv("LF_TEST_HOST", "127.0.0.1"),
        port=int(os.getenv("LF_TEST_PORT", "3306")),
        autocommit=True,
        time_zone="+00:00",
    )


def create(db):
    name = "lf_bench_" + uuid4().hex[:16]
    with db.cursor() as cur:
        cur.execute(f"CREATE DATABASE `{name}` CHARACTER SET utf8mb4")
    return name


def populate(db, name, datasets=30, size=5000, seed=3030):
    # Load physical tables with PK, FK, checks, unique and secondary indexes.
    # This is a synthetic read fixture. No application routines or triggers run here.
    ddl = (ROOT / "database/schema.sql").read_text(encoding="utf-8")
    tables, marker, _ = ddl.partition("DELIMITER $$")
    if not marker or "CREATE TABLE AuditLog" not in tables:
        raise ValueError("Check the table DDL boundary before benchmarking")
    db.database = name
    with db.cursor() as c:
        c.execute(tables)
        while c.nextset():
            pass
        c.execute("INSERT INTO Project(name,audit_rate) VALUES('Read benchmark',0)")
        c.execute("INSERT INTO Label(project_id,label_name) VALUES(1,'A'),(1,'B')")
        for role in ("MANAGER", "ANNOTATOR", "ANNOTATOR", "REVIEWER"):
            c.execute("INSERT INTO AppUser(email,password_hash) VALUES(UUID(),'!')")
            c.execute("INSERT INTO ProjectMember VALUES(1,%s,%s)", (c.lastrowid, role))
        c.execute("CREATE TEMPORARY TABLE seq(n INT PRIMARY KEY)")
        c.executemany("INSERT INTO seq VALUES(%s)", [(i,) for i in range(1, size + 1)])
        for d in range(1, datasets + 1):
            db.start_transaction()
            c.execute(
                "INSERT INTO Dataset(project_id,name,last_image_no) VALUES(1,%s,%s)",
                (f"Dataset {d}", size),
            )
            c.execute(
                """INSERT INTO Image(dataset_id,image_no,file_path,file_sha256,last_case_no)
                         SELECT %s,n,CONCAT('synthetic/',n),UNHEX(SHA2(CONCAT(%s,'/',n),256)),1
                         FROM seq""",
                (d, d),
            )
            for slot in (1, 2):
                c.execute(
                    """INSERT INTO Assignment(dataset_id,image_no,slot_no,annotator_id,assigned_by,assigned_at)
                             SELECT %s,n,%s,%s,1,'2024-01-01' FROM seq""",
                    (d, slot, slot + 1),
                )
            c.execute(
                """INSERT INTO Annotation(assignment_id,label_id,submitted_at)
                         SELECT assignment_id,slot_no,'2024-01-02' FROM Assignment WHERE dataset_id=%s""",
                (d,),
            )
            # Stable distribution, including ties. The last two sort keys break ties.
            c.execute(
                """INSERT INTO ReviewCase(dataset_id,image_no,case_no,case_type,opened_at)
                         SELECT %s,n,1,'DISPUTE',DATE_ADD('2024-01-03', INTERVAL
                           MOD(CRC32(CONCAT(%s,'/',%s,'/',n)),365) DAY) FROM seq""",
                (d, seed, d),
            )
            c.execute(
                """UPDATE ReviewCase SET resolved_at=opened_at+INTERVAL 1 DAY,
                         reviewer_id=4,decision_reason='Synthetic review'
                         WHERE dataset_id=%s AND MOD(image_no+%s+%s,10)<>0""",
                (d, d, seed),
            )
            c.execute(
                """INSERT INTO LabelRevision(dataset_id,image_no,revision_no,label_id,case_no,approved_at)
                         SELECT dataset_id,image_no,1,1,1,resolved_at FROM ReviewCase
                         WHERE dataset_id=%s AND resolved_at IS NOT NULL""",
                (d,),
            )
            c.execute(
                """UPDATE Image i JOIN LabelRevision r USING(dataset_id,image_no)
                         SET i.last_revision_no=1 WHERE i.dataset_id=%s""",
                (d,),
            )
            db.commit()
        c.execute("SELECT COUNT(*), COUNT(open_marker) FROM ReviewCase")
        if c.fetchone() != (datasets * size, datasets * size // 10):
            raise RuntimeError("Unexpected case totals")
