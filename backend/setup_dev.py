"""Bootstrap a local LabelForge MySQL database, service accounts, .env, and optional demo data.

Usage:
    python -m backend.setup_dev [--host 127.0.0.1] [--port 3306] [--database labelforge]
                                [--admin-user root] [--image-root data/build]
                                [--seed-demo | --activate-demo-logins]

Reads MySQL admin password from LF_ADMIN_PASSWORD or prompts securely via getpass.
Never stores admin credentials in .env or Git.
"""
import argparse
import os
import re
import secrets
from getpass import getpass
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import mysql.connector
from dotenv import dotenv_values
from PIL import Image

from .auth import passwords
from .crypto import SEALED, USE_CBC, sealed
from .releases import publish_version

ROOT = Path(__file__).resolve().parents[1]
SAFE_IDENT = re.compile(r"^[A-Za-z0-9_]+$")

DB_SELECT_OBJECTS = (
    "AppUser", "Project", "ProjectMember", "Dataset", "Label", "Image",
    "Assignment", "Annotation", "ReferenceItem", "ReviewCase", "LabelRevision",
    "DatasetVersion", "VersionItem", "AuditLog", "ImageWorkflow", "PublishedDecision", "DailyProjectApproval",
)
WORKFLOW_PROCS = (
    "sp_assign_pair", "sp_cancel_assignment", "sp_reassign",
    "sp_submit_annotation", "sp_resolve_review", "sp_reopen_review",
)
PUBLISHER_SELECT_OBJECTS = (
    "Dataset", "ProjectMember", "LabelRevision", "Label", "Image",
    "Assignment", "Annotation", "ReferenceItem", "ReviewCase", "DatasetVersion",
    "VersionItem", "PublishedDecision",
)


def validate_ident(name: str, label: str) -> str:
    if not SAFE_IDENT.match(name):
        raise ValueError(f"Invalid {label}: {name!r} (only letters, digits, and underscores allowed)")
    return name


def load_env_config(host: str, port: int, database: str, image_root: str | None = None) -> dict[str, str]:
    example = dotenv_values(ROOT / ".env.example")
    current_path = ROOT / ".env"
    current = dotenv_values(current_path) if current_path.exists() else {}
    config: dict[str, str] = {}
    for key, val in example.items():
        config[key] = "" if val is None else str(val)
    for key, val in current.items():
        if val is not None and str(val) != "":
            config[key] = str(val)
    config["LF_DB_HOST"] = host
    config["LF_DB_PORT"] = str(port)
    config["LF_DB_NAME"] = database
    config.setdefault("LF_DB_USER", "lf_db")
    config.setdefault("LF_WORKFLOW_USER", "lf_workflow_api")
    config.setdefault("LF_PUBLISHER_USER", "lf_publisher")
    if image_root:
        config["LF_IMAGE_ROOT"] = image_root
    else:
        config.setdefault("LF_IMAGE_ROOT", "data/build")
    config.setdefault("LF_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174")
    for secret_key in ("LF_DB_PASSWORD", "LF_WORKFLOW_PASSWORD", "LF_PUBLISHER_PASSWORD"):
        if not config.get(secret_key):
            config[secret_key] = secrets.token_urlsafe(24)
    if not config.get("LF_JWT_SECRET") or len(config["LF_JWT_SECRET"].encode()) < 32:
        config["LF_JWT_SECRET"] = secrets.token_hex(32)
    if not config.get("LF_ENC_KEY"):
        config["LF_ENC_KEY"] = secrets.token_hex(32)
    elif not re.fullmatch(r"[0-9a-fA-F]{64}", config["LF_ENC_KEY"]):
        raise SystemExit("LF_ENC_KEY in .env must be exactly 64 hexadecimal characters. Restore the original key.")
    return config


def write_env_file(config: dict[str, str]) -> None:
    lines = [f"{key}={value}" for key, value in config.items()]
    (ROOT / ".env").write_text("\n".join(lines) + "\n", encoding="utf-8")


def provision_users(cursor, database: str, config: dict[str, str]) -> None:
    db_user = validate_ident(config["LF_DB_USER"], "LF_DB_USER")
    wf_user = validate_ident(config["LF_WORKFLOW_USER"], "LF_WORKFLOW_USER")
    pub_user = validate_ident(config["LF_PUBLISHER_USER"], "LF_PUBLISHER_USER")

    # Reusing an account would combine its grants and overwrite its password.
    if len({db_user, wf_user, pub_user}) != 3:
        raise ValueError("Use distinct database, workflow and publisher accounts")

    accounts = (
        (db_user, config["LF_DB_PASSWORD"]),
        (wf_user, config["LF_WORKFLOW_PASSWORD"]),
        (pub_user, config["LF_PUBLISHER_PASSWORD"]),
    )
    for username, password in accounts:
        for host in ("localhost", "127.0.0.1"):
            cursor.execute(f"CREATE USER IF NOT EXISTS `{username}`@'{host}' IDENTIFIED BY %s", (password,))
            cursor.execute(f"ALTER USER `{username}`@'{host}' IDENTIFIED BY %s", (password,))

    for host in ("localhost", "127.0.0.1"):
        # DB account: scoped catalog CRUD & reads
        for obj in DB_SELECT_OBJECTS:
            cursor.execute(f"GRANT SELECT ON `{database}`.`{obj}` TO `{db_user}`@'{host}'")
        cursor.execute(f"GRANT INSERT (email, password_hash, password_iv) ON `{database}`.`AppUser` TO `{db_user}`@'{host}'")
        cursor.execute(f"GRANT INSERT (name, audit_rate, status) ON `{database}`.`Project` TO `{db_user}`@'{host}'")
        cursor.execute(f"GRANT INSERT (project_id, name, status) ON `{database}`.`Dataset` TO `{db_user}`@'{host}'")
        cursor.execute(f"GRANT INSERT (project_id, label_name, is_active) ON `{database}`.`Label` TO `{db_user}`@'{host}'")
        cursor.execute(f"GRANT INSERT ON `{database}`.`ProjectMember` TO `{db_user}`@'{host}'")
        cursor.execute(f"GRANT INSERT (dataset_id, file_path, file_sha256) ON `{database}`.`Image` TO `{db_user}`@'{host}'")
        cursor.execute(f"GRANT INSERT ON `{database}`.`ReferenceItem` TO `{db_user}`@'{host}'")
        cursor.execute(f"GRANT UPDATE (is_active) ON `{database}`.`AppUser` TO `{db_user}`@'{host}'")
        cursor.execute(f"GRANT UPDATE (name, audit_rate, status) ON `{database}`.`Project` TO `{db_user}`@'{host}'")
        cursor.execute(f"GRANT UPDATE (name, status) ON `{database}`.`Dataset` TO `{db_user}`@'{host}'")
        cursor.execute(f"GRANT UPDATE (label_name, is_active) ON `{database}`.`Label` TO `{db_user}`@'{host}'")
        cursor.execute(f"GRANT UPDATE (project_role) ON `{database}`.`ProjectMember` TO `{db_user}`@'{host}'")
        for obj in ("ProjectMember", "Project", "Dataset", "Label"):
            cursor.execute(f"GRANT DELETE ON `{database}`.`{obj}` TO `{db_user}`@'{host}'")

        # WORKFLOW account: execute only the six workflow procedures
        for proc in WORKFLOW_PROCS:
            cursor.execute(f"GRANT EXECUTE ON PROCEDURE `{database}`.`{proc}` TO `{wf_user}`@'{host}'")

        # PUBLISHER account: version assembly, seal and comparison reads
        cursor.execute(f"GRANT EXECUTE ON PROCEDURE `{database}`.`sp_begin_version` TO `{pub_user}`@'{host}'")
        cursor.execute(f"GRANT INSERT ON `{database}`.`VersionItem` TO `{pub_user}`@'{host}'")
        cursor.execute(f"GRANT UPDATE (published_at, csv_sha256) ON `{database}`.`DatasetVersion` TO `{pub_user}`@'{host}'")
        # _require_manager only needs identity and active status for its locking read.
        cursor.execute(f"GRANT SELECT (user_id, is_active) ON `{database}`.`AppUser` TO `{pub_user}`@'{host}'")
        for obj in PUBLISHER_SELECT_OBJECTS:
            cursor.execute(f"GRANT SELECT ON `{database}`.`{obj}` TO `{pub_user}`@'{host}'")

    cursor.execute("FLUSH PRIVILEGES")


def make_png_bytes(color: str) -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (128, 128), color).save(buffer, "PNG")
    return buffer.getvalue()


def seed_demo(conn, config: dict[str, str]) -> None:
    image_root = (ROOT / config["LF_IMAGE_ROOT"]).resolve()
    images_dir = image_root / "images"
    images_dir.mkdir(parents=True, exist_ok=True)

    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM AppUser")
        if cur.fetchone()[0] != 0:
            print("Database already has users; skipping demo seed.")
            return

        demo_users = [
            ("admin@example.test", "Administrator", True, None),
            ("manager@example.test", "Manager", False, "MANAGER"),
            ("alice@example.test", "Annotator", False, "ANNOTATOR"),
            ("bao@example.test", "Annotator", False, "ANNOTATOR"),
            ("chi@example.test", "Annotator", False, "ANNOTATOR"),
            ("reviewer@example.test", "Reviewer", False, "REVIEWER"),
        ]
        creds: list[tuple[str, str, str]] = []
        user_ids: dict[str, int] = {}
        cur.execute(USE_CBC)

        conn.start_transaction()
        try:
            for email, role_label, is_admin, _ in demo_users:
                raw_pw = secrets.token_urlsafe(12)
                cur.execute(
                    f"INSERT INTO AppUser(email, password_hash, password_iv, is_admin) VALUES (%s, {SEALED}, %s)",
                    (email, *sealed(passwords.hash(raw_pw), config["LF_ENC_KEY"]), 1 if is_admin else 0),
                )
                user_ids[email] = cur.lastrowid
                creds.append((email, role_label, raw_pw))

            cur.execute("INSERT INTO Project(name, audit_rate, status) VALUES (%s, %s, 'ACTIVE')",
                        ("Traffic Signs Demo", 0.10))
            project_id = cur.lastrowid

            for email, _, _, project_role in demo_users:
                if project_role:
                    cur.execute(
                        "INSERT INTO ProjectMember(project_id, user_id, project_role) VALUES (%s, %s, %s)",
                        (project_id, user_ids[email], project_role),
                    )

            for label_name in ("No parking", "No stopping", "Speed limit 50"):
                cur.execute("INSERT INTO Label(project_id, label_name, is_active) VALUES (%s, %s, 1)",
                            (project_id, label_name))
            cur.execute("SELECT label_name, label_id FROM Label WHERE project_id = %s", (project_id,))
            label_ids = dict(cur.fetchall())

            ds_colors = {
                "Demo Dataset 1": [
                    "#c0392b", "#e74c3c", "#d35400", "#e67e22", "#f1c40f",
                    "#27ae60", "#16a085", "#2980b9", "#8e44ad", "#2c3e50",
                ],
                "Demo Dataset 2": ["#34495e", "#1abc9c"],
            }
            dataset_ids: list[int] = []
            for ds_name, colors in ds_colors.items():
                cur.execute("INSERT INTO Dataset(project_id, name, status) VALUES (%s, %s, 'ACTIVE')",
                            (project_id, ds_name))
                ds_id = cur.lastrowid
                dataset_ids.append(ds_id)
                for color in colors:
                    png = make_png_bytes(color)
                    rel = f"images/{secrets.token_hex(16)}.png"
                    (image_root / rel).write_bytes(png)
                    cur.execute(
                        "INSERT INTO Image(dataset_id, file_path, file_sha256) VALUES (%s, %s, %s)",
                        (ds_id, rel, sha256(png).digest()),
                    )

            ds1, ds2 = dataset_ids
            l_parking = label_ids["No parking"]
            l_stopping = label_ids["No stopping"]
            l_speed50 = label_ids["Speed limit 50"]

            # Register hidden reference answer BEFORE any assignments exist
            cur.execute(
                "INSERT INTO ReferenceItem(dataset_id, image_no, verified_label_id) VALUES (%s, %s, %s)",
                (ds1, 9, l_stopping),
            )

            # Start at audit_rate = 0 so routing during seeding is deterministic
            cur.execute("UPDATE Project SET audit_rate = 0 WHERE project_id = %s", (project_id,))
            conn.commit()
        except BaseException:
            conn.rollback()
            raise

        def call_proc(proc: str, *args) -> None:
            placeholders = ", ".join(["%s"] * len(args))
            cur.execute(f"CALL {proc}({placeholders})", args)
            while cur.nextset():
                pass

        def live_assignments(ds_id: int, image_no: int) -> dict[int, int]:
            cur.execute(
                "SELECT slot_no, assignment_id FROM Assignment "
                "WHERE dataset_id = %s AND image_no = %s AND live_marker = 1",
                (ds_id, image_no),
            )
            return dict(cur.fetchall())

        def open_case_no(ds_id: int, image_no: int) -> int:
            cur.execute(
                "SELECT case_no FROM ReviewCase "
                "WHERE dataset_id = %s AND image_no = %s AND open_marker = 1",
                (ds_id, image_no),
            )
            return cur.fetchone()[0]

        mgr = user_ids["manager@example.test"]
        alice = user_ids["alice@example.test"]
        bao = user_ids["bao@example.test"]
        chi = user_ids["chi@example.test"]
        rev = user_ids["reviewer@example.test"]

        # Image 1: AUTO_APPROVED (rev 1) -> will be corrected to "No stopping" in V2
        call_proc("sp_assign_pair", ds1, 1, mgr, alice, bao)
        s = live_assignments(ds1, 1)
        call_proc("sp_submit_annotation", ds1, 1, alice, s[1], l_parking)
        call_proc("sp_submit_annotation", ds1, 1, bao, s[2], l_parking)

        # Image 2: DISPUTE -> resolved as "Speed limit 50"
        call_proc("sp_assign_pair", ds1, 2, mgr, alice, bao)
        s = live_assignments(ds1, 2)
        call_proc("sp_submit_annotation", ds1, 2, alice, s[1], l_parking)
        call_proc("sp_submit_annotation", ds1, 2, bao, s[2], l_speed50)
        call_proc("sp_resolve_review", ds1, 2, rev, open_case_no(ds1, 2), l_speed50, "Verified speed limit sign")

        # Image 10: AUDIT with correction (both picked No parking, audit caught No stopping)
        cur.execute("UPDATE Project SET audit_rate = 1 WHERE project_id = %s", (project_id,))
        try:
            call_proc("sp_assign_pair", ds1, 10, mgr, alice, chi)
            s = live_assignments(ds1, 10)
            call_proc("sp_submit_annotation", ds1, 10, alice, s[1], l_parking)
            call_proc("sp_submit_annotation", ds1, 10, chi, s[2], l_parking)
            call_proc("sp_resolve_review", ds1, 10, rev, open_case_no(ds1, 10),
                      l_stopping, "Audit caught shared error: No stopping")
        finally:
            cur.execute("UPDATE Project SET audit_rate = 0 WHERE project_id = %s", (project_id,))

        # Image 9: Hidden ReferenceItem (Alice correct, Bao wrong; excluded from releases)
        call_proc("sp_assign_pair", ds1, 9, mgr, alice, bao)
        s = live_assignments(ds1, 9)
        call_proc("sp_submit_annotation", ds1, 9, alice, s[1], l_stopping)
        call_proc("sp_submit_annotation", ds1, 9, bao, s[2], l_parking)
        call_proc("sp_resolve_review", ds1, 9, rev, open_case_no(ds1, 9), l_stopping, "Verified reference sign")

        # Publish V1 (contains images 1, 2, 10; excludes reference image 9)
        v1 = publish_version(conn, ds1, mgr)

        # Reopen & correct Image 1 (rev 1 "No parking" -> rev 2 "No stopping")
        call_proc("sp_reopen_review", ds1, 1, rev, "Label should be No stopping")
        call_proc("sp_resolve_review", ds1, 1, rev, open_case_no(ds1, 1),
                  l_stopping, "Corrected from No parking to No stopping")

        # Image 3: AUTO_APPROVED (added in V2)
        call_proc("sp_assign_pair", ds1, 3, mgr, alice, chi)
        s = live_assignments(ds1, 3)
        call_proc("sp_submit_annotation", ds1, 3, alice, s[1], l_speed50)
        call_proc("sp_submit_annotation", ds1, 3, chi, s[2], l_speed50)

        # Publish V2 (compare V1->V2: image 1 CHANGED, image 3 ADDED)
        v2 = publish_version(conn, ds1, mgr)

        # Image 4: IN_REVIEW (open DISPUTE left in queue for Reviewer UI)
        call_proc("sp_assign_pair", ds1, 4, mgr, alice, bao)
        s = live_assignments(ds1, 4)
        call_proc("sp_submit_annotation", ds1, 4, alice, s[1], l_parking)
        call_proc("sp_submit_annotation", ds1, 4, bao, s[2], l_stopping)

        # Image 5: IN_PROGRESS (Alice submitted, Bao pending)
        call_proc("sp_assign_pair", ds1, 5, mgr, alice, bao)
        s = live_assignments(ds1, 5)
        call_proc("sp_submit_annotation", ds1, 5, alice, s[1], l_stopping)

        # Image 6: ASSIGNED (both pending)
        call_proc("sp_assign_pair", ds1, 6, mgr, alice, bao)

        # Image 7: VACANT (slot 2 cancelled)
        call_proc("sp_assign_pair", ds1, 7, mgr, alice, bao)
        s = live_assignments(ds1, 7)
        call_proc("sp_cancel_assignment", ds1, 7, mgr, s[2], "Annotator unavailable")

        # Image 8 in ds1 & Images 1-2 in ds2 stay UNASSIGNED

        # Restore default 10% audit rate for future interactive testing
        cur.execute("UPDATE Project SET audit_rate = 0.10 WHERE project_id = %s", (project_id,))

    local_dir = ROOT / ".local"
    local_dir.mkdir(parents=True, exist_ok=True)
    lines = [
        "# LabelForge Local Demo Accounts",
        "",
        "> Local development credentials only. Do not commit this file.",
        "",
        "| Email | Role | Password |",
        "| --- | --- | --- |",
    ]
    for email, role_label, raw_pw in creds:
        lines.append(f"| `{email}` | {role_label} | `{raw_pw}` |")
    (local_dir / "demo-accounts.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        f"Seeded integration demo: 6 users, 1 project, 3 labels, 2 datasets "
        f"(ds{ds1}: 10 images with all 6 workflow states + 1 hidden reference + V{v1}/V{v2}; "
        f"ds{ds2}: 2 unassigned images). Credentials written to .local/demo-accounts.md"
    )


def activate_demo_logins(conn, database: str, key: str) -> None:
    """Replace disabled ('!') fixture passwords from data.seed_workflow and ensure an admin exists."""
    creds: list[tuple[str, str, str]] = []
    with conn.cursor() as cur:
        cur.execute(USE_CBC)
        conn.start_transaction()
        try:
            cur.execute(
                """
                SELECT u.user_id, u.email, u.is_admin,
                       GROUP_CONCAT(DISTINCT m.project_role ORDER BY m.project_role SEPARATOR ', ') AS roles
                FROM AppUser u
                LEFT JOIN ProjectMember m ON m.user_id = u.user_id
                WHERE u.password_hash = '!'
                GROUP BY u.user_id, u.email, u.is_admin
                ORDER BY u.user_id
                FOR UPDATE
                """
            )
            disabled_users = cur.fetchall()
            cur.execute("SELECT COUNT(*) FROM AppUser WHERE is_admin = 1")
            has_admin = cur.fetchone()[0] > 0

            if not disabled_users and has_admin:
                conn.rollback()
                print(
                    "No disabled ('!') accounts found and an administrator already exists; "
                    "existing passwords were left unchanged."
                )
                return

            if not has_admin:
                raw_pw = secrets.token_urlsafe(12)
                cur.execute(
                    f"INSERT INTO AppUser(email, password_hash, password_iv, is_admin) VALUES (%s, {SEALED}, 1)",
                    ("admin@example.invalid", *sealed(passwords.hash(raw_pw), key)),
                )
                creds.append(("admin@example.invalid", "Administrator", raw_pw))

            for user_id, email, is_admin, roles in disabled_users:
                raw_pw = secrets.token_urlsafe(12)
                cur.execute(
                    "UPDATE AppUser SET password_hash = AES_ENCRYPT(%s, UNHEX(%s), UNHEX(%s)), "
                    "password_iv = UNHEX(%s) WHERE user_id = %s",
                    (*sealed(passwords.hash(raw_pw), key), user_id),
                )
                role_label = "Administrator" if is_admin else (roles or "User")
                creds.append((email, role_label, raw_pw))

            conn.commit()
        except BaseException:
            conn.rollback()
            raise

    local_dir = ROOT / ".local"
    local_dir.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# LabelForge Local Demo Accounts (`{database}`)",
        "",
        "> Local development credentials only. Do not commit this file.",
        "",
        "| Email | Role | Password |",
        "| --- | --- | --- |",
    ]
    for email, role_label, raw_pw in creds:
        lines.append(f"| `{email}` | {role_label} | `{raw_pw}` |")
    (local_dir / "demo-accounts.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        f"Activated {len(creds)} demo login(s) in `{database}` "
        f"({len(disabled_users)} fixture account(s) updated). "
        f"Credentials written to .local/demo-accounts.md"
    )


def encrypt_existing_hashes(cur, key: str) -> int:
    """Wrap Argon2 hashes stored without an IV (upgraded installations). Safe to repeat."""
    cur.execute(USE_CBC)
    cur.execute("SELECT user_id, password_hash FROM AppUser "
                "WHERE password_iv IS NULL AND password_hash LIKE '$argon2%'")
    found = cur.fetchall()
    for user_id, digest in found:
        cur.execute("UPDATE AppUser SET password_hash = AES_ENCRYPT(%s, UNHEX(%s), UNHEX(%s)), "
                    "password_iv = UNHEX(%s) WHERE user_id = %s AND password_iv IS NULL",
                    (*sealed(bytes(digest).decode(), key), user_id))
    return len(found)


def main() -> None:
    parser = argparse.ArgumentParser(description="Setup local LabelForge MySQL database and .env.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=3306)
    parser.add_argument("--database", default="labelforge")
    parser.add_argument("--admin-user", default="root")
    parser.add_argument("--image-root", default=None,
                        help="Override LF_IMAGE_ROOT in .env (e.g. data/build)")
    parser.add_argument("--seed-demo", action="store_true")
    parser.add_argument("--activate-demo-logins", action="store_true",
                        help="Replace disabled ('!') fixture passwords from data.seed_workflow with "
                             "random Argon2 logins and ensure an admin exists")
    args = parser.parse_args()
    if args.seed_demo and args.activate_demo_logins:
        parser.error("Choose either --seed-demo or --activate-demo-logins, not both")

    database = validate_ident(args.database, "database name")
    admin_password = os.environ.get("LF_ADMIN_PASSWORD")
    if admin_password is None:
        admin_password = getpass(f"MySQL password for {args.admin_user}@{args.host}: ")

    config = load_env_config(args.host, args.port, database, image_root=args.image_root)

    with mysql.connector.connect(
        host=args.host,
        port=args.port,
        user=args.admin_user,
        password=admin_password,
        charset="utf8mb4",
        autocommit=True,
    ) as conn, conn.cursor() as cur:
        cur.execute(f"CREATE DATABASE IF NOT EXISTS `{database}` CHARACTER SET utf8mb4")
        conn.database = database
        cur.execute("SHOW TABLES")
        if not cur.fetchall():
            schema = (ROOT / "database" / "schema.sql").read_text(encoding="utf-8")
            cur.execute(schema)
            while cur.nextset():
                pass
            print(f"Installed schema.sql into `{database}`.")
        else:
            print(f"Database `{database}` already contains tables; skipping schema.sql.")

        # Keep existing installations on their original image root when rerunning setup.
        if args.seed_demo and not args.image_root:
            cur.execute("SELECT EXISTS(SELECT 1 FROM AppUser)")
            if not cur.fetchone()[0]:
                config["LF_IMAGE_ROOT"] = "data/demo"
        elif args.activate_demo_logins and not args.image_root:
            # A previous color demo may have set LF_IMAGE_ROOT in .env.
            if config["LF_IMAGE_ROOT"] == "data/demo":
                config["LF_IMAGE_ROOT"] = "data/build"

        env_path = ROOT / ".env"
        if not (env_path.exists() and dotenv_values(env_path).get("LF_ENC_KEY")):
            cur.execute("SELECT EXISTS(SELECT 1 FROM AppUser WHERE password_iv IS NOT NULL)")
            if cur.fetchone()[0]:
                raise SystemExit("This database already has encrypted passwords. "
                                 "Put its LF_ENC_KEY back into .env and run setup again.")

        provision_users(cur, database, config)
        print(f"Provisioned MySQL accounts: {config['LF_DB_USER']}, {config['LF_WORKFLOW_USER']}, {config['LF_PUBLISHER_USER']}.")
        write_env_file(config)
        print("Updated .env.")
        # Only after the key is saved, so encrypted rows can never outlive it.
        if wrapped := encrypt_existing_hashes(cur, config["LF_ENC_KEY"]):
            print(f"Encrypted {wrapped} existing password hash(es).")

        if args.seed_demo:
            seed_demo(conn, config)
        elif args.activate_demo_logins:
            activate_demo_logins(conn, database, config["LF_ENC_KEY"])


if __name__ == "__main__":
    main()
