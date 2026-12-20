"""Import one verified bundle into a dedicated, empty demo schema."""
import argparse
import os
from pathlib import Path

import mysql.connector

from data.preparation.validate import rows, validate

PROJECT = "LabelForge Demo"
DATASET = "Vietnam Traffic Signs"


def options(*, allow_init=False):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=Path("data/build"))
    parser.add_argument("--database", required=True, help="Dedicated database ending in _demo")
    if allow_init:
        parser.add_argument("--init-schema", action="store_true",
                            help="Install schema.sql in an existing empty demo database")
    args = parser.parse_args()
    if not args.database.lower().endswith("_demo"):
        parser.error("Use a dedicated database ending in _demo")
    validate(args.bundle)
    return args


def connect(args):
    return mysql.connector.connect(
        user=os.environ["LF_DB_USER"], password=os.getenv("LF_DB_PASSWORD", ""),
        host=os.getenv("LF_DB_HOST", "127.0.0.1"), port=int(os.getenv("LF_DB_PORT", 3306)),
        database=args.database, charset="utf8mb4", autocommit=True,
    )


def load_bundle(db, root):
    with db.cursor() as cur:
        cur.execute("SELECT GET_LOCK(CONCAT('lf:',MD5(DATABASE())),0)")
        if cur.fetchone()[0] != 1:
            raise RuntimeError("Demo database is busy")
        try:
            db.start_transaction()
            cur.execute("SELECT EXISTS(SELECT 1 FROM Project) OR EXISTS(SELECT 1 FROM AppUser)")
            if cur.fetchone()[0]:
                raise ValueError("Import requires a fresh demo schema. No records replaced.")
            cur.execute("INSERT INTO Project(name,audit_rate) VALUES(%s,0)", (PROJECT,))
            project = cur.lastrowid
            cur.execute("INSERT INTO Dataset(project_id,name) VALUES(%s,%s)", (project, DATASET))
            dataset = cur.lastrowid
            labels, images = {}, {}
            for local, _, name, _ in rows(root/"labels.csv", "label_id project_id label_name is_active"):
                cur.execute("INSERT INTO Label(project_id,label_name) VALUES (%s,%s)", (project, name))
                labels[int(local)] = cur.lastrowid
            for d, n, path, digest in rows(root/"images.csv", "dataset_id image_no file_path file_sha256"):
                cur.execute("INSERT INTO Image(dataset_id,file_path,file_sha256) VALUES(%s,%s,%s)",
                            (dataset, path, bytes.fromhex(digest)))
                cur.execute("SELECT last_image_no FROM Dataset WHERE dataset_id=%s FOR UPDATE", (dataset,))
                images[int(d), int(n)] = cur.fetchone()[0]
            for d, n, label in rows(root/"private/reference_items.csv", "dataset_id image_no verified_label_id"):
                cur.execute("INSERT INTO ReferenceItem(dataset_id,image_no,verified_label_id) VALUES(%s,%s,%s)",
                            (dataset, images[int(d), int(n)], labels[int(label)]))
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            cur.execute("SELECT RELEASE_LOCK(CONCAT('lf:',MD5(DATABASE())))")
            cur.fetchall()
    print(f"Committed project {project}, dataset {dataset}: {len(images)} images, {len(labels)} labels")


if __name__ == "__main__":
    args = options(allow_init=True)
    with connect(args) as db:
        if args.init_schema:
            with db.cursor() as cur:
                cur.execute("SHOW TABLES")
                if cur.fetchall():
                    raise ValueError("Schema initialization requires an empty database")
                schema = Path(__file__).resolve().parents[1]/"database/schema.sql"
                cur.execute(schema.read_text(encoding="utf-8"))
                while cur.nextset():
                    pass
        load_bundle(db, args.bundle)
