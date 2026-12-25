"""Verify the private teaching package or populate new, disposable demo schemas."""
import argparse
import json
import os
import re
import subprocess
import sys
from getpass import getpass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(*args, env=None):
    subprocess.run([sys.executable, *args], cwd=ROOT, env=env, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="Extracted private kit, outside the repository")
    parser.add_argument("--load", choices=["ordinary", "reviewed", "history"])
    parser.add_argument("--prefix", default="lfclass")
    parser.add_argument("--admin", default="root")
    args = parser.parse_args()
    kit = args.package.resolve()
    if kit.is_relative_to(ROOT):
        parser.error("Extract private inputs outside the repository")
    if not re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,30}", args.prefix):
        parser.error("Choose a short alphanumeric prefix beginning with a letter")
    for name in ("ordinary", "reviewed"):
        run("-m", "data.verify_demo", "--bundle", kit / name, "--variant", name)
    run("scripts/check_report.py", "--history", kit / "trends")
    if not args.load:
        return

    import mysql.connector
    db = f"{args.prefix}_{args.load}_demo"
    password = getpass(f"Local MySQL password for {args.admin}: ")
    env = dict(os.environ, LF_DB_USER=args.admin, LF_DB_PASSWORD=password,
               LF_DB_HOST="127.0.0.1", LF_DB_PORT="3306")
    if args.load == "history":
        target = ROOT / ".local" / db
        run("-m", "data.seed_analytics", "--database", db, "--bundle", kit / "reviewed",
            "--expected", target, "--seed", "3030", env=env)
        run("scripts/check_report.py", "--history", target)
        for path in target.glob("project-*.json"):
            expected = kit / "trends" / path.name
            if json.loads(path.read_bytes()) != json.loads(expected.read_bytes()):
                raise ValueError(f"Different history in {path.name}")
    else:
        with mysql.connector.connect(host="127.0.0.1", user=args.admin,
                                     password=password) as cn, cn.cursor() as cur:
            cur.execute(f"CREATE DATABASE `{db}` CHARACTER SET utf8mb4")
        options = ["--database", db, "--bundle", kit / args.load]
        run("-m", "data.import_dataset", *options, "--init-schema", env=env)
        run("-m", "data.seed_workflow", *options, env=env)
    print(f"Loaded {db}. See docs/reproduce.md to enable local demo logins.")


if __name__ == "__main__":
    main()
