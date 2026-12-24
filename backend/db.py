"""Connections for catalog queries, transactional workflows and release publishing."""
import os
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

import mysql.connector
from dotenv import load_dotenv
from fastapi import Depends, HTTPException
from mysql.connector.abstracts import MySQLConnectionAbstract

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def connect(account="DB"):
    return mysql.connector.connect(
        host=os.getenv("LF_DB_HOST", "127.0.0.1"),
        port=int(os.getenv("LF_DB_PORT", "3306")),
        database=os.environ["LF_DB_NAME"],
        user=os.environ[f"LF_{account}_USER"],
        password=os.environ[f"LF_{account}_PASSWORD"],
        autocommit=True,
        charset="utf8mb4",
        time_zone="+00:00",
        connection_timeout=5,
    )


def database():
    with connect() as db:
        yield db


DB = Annotated[MySQLConnectionAbstract, Depends(database)]


@contextmanager
def transaction(db):
    db.start_transaction()
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


@contextmanager
def audited_transaction(db, actor_id: int):
    """Scope the catalog triggers' actor to this write, even on rollback."""
    with transaction(db):
        execute(db, "SET @lf_actor = %s", (actor_id,))
        try:
            yield
        finally:
            # Session variables survive both COMMIT and ROLLBACK.
            execute(db, "SET @lf_actor = NULL")


def rows(db, sql, args=()):
    with db.cursor(dictionary=True, prepared=True) as cursor:
        cursor.execute(sql, args)
        return cursor.fetchall()


def one(db, sql, args=()):
    results = rows(db, sql, args)
    if not results:
        raise HTTPException(404, "Record not found")
    return results[0]


def execute(db, sql, args=()):
    with db.cursor(prepared=True) as cursor:
        cursor.execute(sql, args)
        return cursor.lastrowid


def contains(q):
    """LIKE pattern that treats %, _ and backslash in user input as ordinary characters."""
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def image_number(q):
    """The UI shows images as #12, so accept the same text in a search."""
    return contains(q.removeprefix("#") or q)


def ordering(columns, sort, order, *tiebreak):
    """ORDER BY built only from the fixed column map of a route; user text never reaches the SQL."""
    direction = "DESC" if order == "desc" else "ASC"
    return " ORDER BY " + ", ".join(f"{column} {direction}" for column in (columns[sort], *tiebreak))


def workflow(procedure, dataset_id, image_no, actor_id, *values):
    # Procedures are fixed by the route. They own their transaction, including rollback.
    args = (dataset_id, image_no, actor_id, *values)
    placeholders = ", ".join(["%s"] * len(args))
    with connect("WORKFLOW") as db, db.cursor(prepared=True) as cursor:
        cursor.execute(f"CALL {procedure}({placeholders})", args)
        while cursor.nextset():
            pass
