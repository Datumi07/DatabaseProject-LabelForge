"""End-to-end HTTP tests against an isolated schema, enabled with LF_TEST_HOST."""
import os
import secrets
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4


class LabelNameValidationTests(unittest.TestCase):
    def test_rejects_leading_tab_before_trim(self):
        from pydantic import ValidationError
        from backend.schemas import LabelInput, LabelUpdate

        with self.assertRaises(ValidationError):
            LabelInput(label_name="\tNo parking")
        with self.assertRaises(ValidationError):
            LabelUpdate(label_name="\tNo parking", is_active=True)
        self.assertEqual(LabelInput(label_name="  No parking  ").label_name, "No parking")

    def test_rejects_leading_cr_before_trim(self):
        from pydantic import ValidationError
        from backend.schemas import LabelInput, LabelUpdate

        with self.assertRaises(ValidationError):
            LabelInput(label_name="\rNo parking")
        with self.assertRaises(ValidationError):
            LabelUpdate(label_name="\rNo parking", is_active=True)


@unittest.skipUnless(os.getenv("LF_TEST_HOST"), "Set LF_TEST_HOST to run API integration tests")
class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import mysql.connector
        from fastapi.testclient import TestClient
        from PIL import Image
        from backend.auth import passwords
        from backend.main import app
        from backend.setup_dev import provision_users

        name = "lf_test_" + uuid4().hex
        user = os.environ["LF_TEST_USER"]
        password = os.getenv("LF_TEST_PASSWORD", "")
        host = os.environ["LF_TEST_HOST"]
        port = os.getenv("LF_TEST_PORT", "3306")
        db = mysql.connector.connect(host=host, port=int(port), user=user, password=password, autocommit=True)
        cls.addClassCleanup(db.close)
        cursor = db.cursor()
        cls.addClassCleanup(cursor.close)
        cursor.execute(f"CREATE DATABASE {name}")
        cls.addClassCleanup(cursor.execute, f"DROP DATABASE {name}")
        db.database = name
        schema = Path(__file__).resolve().parents[1] / "database" / "schema.sql"
        cursor.execute(schema.read_text(encoding="utf-8"))
        while cursor.nextset():
            pass
        env = {"LF_DB_NAME": name, "LF_DB_HOST": host, "LF_DB_PORT": port,
               "LF_JWT_SECRET": secrets.token_hex(32), "LF_ENC_KEY": secrets.token_hex(32)}
        suffix = uuid4().hex[:10]
        svc_accounts = {
            "DB": f"lf_t_db_{suffix}",
            "WORKFLOW": f"lf_t_wf_{suffix}",
            "PUBLISHER": f"lf_t_pub_{suffix}",
        }
        for key, svc_user in svc_accounts.items():
            env[f"LF_{key}_USER"] = svc_user
            env[f"LF_{key}_PASSWORD"] = secrets.token_urlsafe(24)
        try:
            provision_users(cursor, name, env)
            for svc_user in svc_accounts.values():
                for acct_host in ("localhost", "127.0.0.1"):
                    cls.addClassCleanup(cursor.execute, f"DROP USER IF EXISTS `{svc_user}`@'{acct_host}'")
        except mysql.connector.Error as err:
            if err.errno in (1044, 1142, 1227) and os.getenv("LF_TEST_ALLOW_SHARED_USER") == "1":
                for key in ("DB", "WORKFLOW", "PUBLISHER"):
                    env[f"LF_{key}_USER"] = user
                    env[f"LF_{key}_PASSWORD"] = password
            else:
                raise
        config = patch.dict(os.environ, env)
        config.start()
        cls.addClassCleanup(config.stop)
        files = TemporaryDirectory()
        cls.addClassCleanup(files.cleanup)
        images = patch("backend.workflows.IMAGE_ROOT", Path(files.name))
        images.start()
        cls.addClassCleanup(images.stop)
        output = BytesIO()
        Image.new("RGB", (8, 8), "blue").save(output, "PNG")
        cls.png = output.getvalue()
        cls.client = TestClient(app)
        cls.addClassCleanup(cls.client.close)
        cls.headers = {}
        pw = secrets.token_urlsafe(18)
        digest = passwords.hash(pw)
        from backend.crypto import SEALED, USE_CBC, sealed
        cursor.execute(USE_CBC)
        for account in ("manager", "alice", "bao", "reviewer", "outsider"):
            email = account + "@example.test"
            cursor.execute(f"INSERT INTO AppUser(email,password_hash,password_iv,is_admin) VALUES(%s,{SEALED},%s)",
                           (email, *sealed(digest, env["LF_ENC_KEY"]), account == "manager"))
            login = cls.client.post("/api/auth/token", data={"username": email, "password": pw})
            login.raise_for_status()
            cls.headers[account] = {"Authorization": "Bearer " + login.json()["access_token"]}

    def api(self, who, method, path, expected=200, **kwargs):
        response = self.client.request(method, "/api" + path, headers=self.headers[who], **kwargs)
        self.assertEqual(response.status_code, expected, (path, response.content[:300]))
        if expected == 204:
            self.assertEqual(response.content, b"")
            return None
        if "json" in response.headers.get("content-type", ""):
            return response.json()
        return response.content

    def setUp(self):
        project = self.api("manager", "POST", "/projects", 201, json={"name": "Signs", "audit_rate": 0})
        self.project = f"/projects/{project['project_id']}"
        for uid, role in [(2, "ANNOTATOR"), (3, "ANNOTATOR"), (4, "REVIEWER")]:
            self.api("manager", "PUT", f"{self.project}/members/{uid}", 204, json={"project_role": role})
        self.labels = [self.api("manager", "POST", self.project + "/labels", 201,
                                json={"label_name": label})["label_id"] for label in ("A", "B")]
        self.dataset = self.create_dataset()
        self.image = self.dataset + "/images/1"

    def create_dataset(self):
        ds = self.api("manager", "POST", self.project + "/datasets", 201, json={"name": "Images"})
        path = f"/datasets/{ds['dataset_id']}"
        result = self.api("manager", "POST", path + "/images", 201, files={"file": ("example.png", self.png)})
        self.assertEqual(result, {"dataset_id": ds["dataset_id"], "image_no": 1})
        return path

    def assign(self):
        self.api("manager", "POST", self.image + "/assignments", 204,
                 json={"first_annotator": 2, "second_annotator": 3})
        return [self.api(user, "GET", self.dataset + "/tasks")[0]["assignment_id"] for user in ("alice", "bao")]

    def test_publisher_account_scope(self):
        from backend.db import connect
        from mysql.connector import Error

        if os.environ["LF_PUBLISHER_USER"] == os.environ["LF_DB_USER"]:
            self.skipTest("Shared test account cannot establish publisher isolation")
        with connect("PUBLISHER") as db, db.cursor() as cur:
            cur.execute("SELECT VERSION()")
            version = cur.fetchone()[0]
            cur.execute("SELECT user_id, is_active FROM AppUser LIMIT 0")
            cur.fetchall()
            denied = []
            for column in ("email", "password_hash", "password_iv", "is_admin"):
                with self.assertRaises(Error) as error:
                    cur.execute(f"SELECT {column} FROM AppUser LIMIT 0")
                self.assertIn(error.exception.errno, (1142, 1143))
                denied.append(f"{column}={error.exception.errno}")
            print(f"MySQL {version} publisher AppUser: allowed user_id,is_active | denied "
                  + ",".join(denied), flush=True)

    def test_account_revocation_and_catalog_scope(self):
        self.api("alice", "GET", "/users", 403)
        self.api("alice", "POST", self.project + "/datasets", 403, json={"name": "Forbidden"})
        self.api("manager", "GET", "/admin/projects")
        email = "temporary@example.test"
        password = secrets.token_urlsafe(16)
        user = self.api("manager", "POST", "/users", 201, json={"email": email, "password": password})
        self.assertNotIn("password_hash", user)
        self.assertNotIn("password_iv", user)
        login = self.client.post("/api/auth/token", data={"username": email, "password": password})
        self.headers["temporary"] = {"Authorization": "Bearer " + login.json()["access_token"]}
        member = f"{self.project}/members/{user['user_id']}"
        self.api("manager", "PUT", member, 204, json={"project_role": "ANNOTATOR"})
        self.api("temporary", "GET", self.project)
        self.api("manager", "PUT", member, 204, json={"project_role": "REVIEWER"})
        self.api("manager", "DELETE", member, 204)
        self.api("temporary", "GET", self.project, 403)
        self.api("manager", "PUT", f"/users/{user['user_id']}/status", 204, json={"is_active": False})
        self.api("temporary", "GET", "/auth/me", 401)
        entries = self.api("manager", "GET", "/audit?limit=5")
        uid = str(user["user_id"])
        key = self.project.split("/")[-1] + "/" + uid
        self.assertEqual([(e["actor_id"], e["action"], e["entity_key"], e["detail"])
                          for e in reversed(entries)], [
            (1, "USER_CREATED", uid, "is_active=1"),
            (1, "MEMBER_GRANTED", key, "ANNOTATOR"),
            (1, "MEMBER_UPDATED", key, "ANNOTATOR -> REVIEWER"),
            (1, "MEMBER_REVOKED", key, "REVIEWER"),
            (1, "USER_DEACTIVATED", uid, "is_active=0"),
        ])

    def test_ownership_and_composite_keys(self):
        self.assertEqual(self.client.get("/api/projects").status_code, 401)
        self.api("outsider", "GET", self.dataset + "/images", 403)
        self.api("alice", "GET", self.image + "/content", 404)
        self.assertEqual(self.api("manager", "GET", self.dataset + "/images")[0]["approved_label_id"], None)
        self.api("manager", "POST", self.dataset + "/images/999/assignments", 404,
                 json={"first_annotator": 2, "second_annotator": 3})
        a, b = self.assign()
        self.assertEqual(self.api("alice", "GET", self.image + "/content"), self.png)
        other = self.create_dataset()
        body = {"assignment_id": a, "label_id": self.labels[0]}
        self.api("alice", "POST", other + "/images/1/annotations", 403, json=body)
        self.api("bao", "POST", self.image + "/annotations", 403, json=body)
        self.api("alice", "POST", self.image + "/annotations", 422, json={**body, "actor_id": 3})
        self.api("alice", "POST", self.image + "/annotations", 204, json=body)
        self.api("alice", "POST", self.image + "/annotations", 409, json=body)
        task = self.api("bao", "GET", self.dataset + "/tasks")[0]
        self.assertEqual(task["assignment_id"], b)
        self.assertIsNone(task["label_id"])
        self.api("bao", "GET", self.dataset + "/reviews", 403)
        self.api("bao", "GET", self.dataset + "/assignments", 403)
        self.api("bao", "POST", self.dataset + "/versions", 403)
        self.api("manager", "DELETE", self.project, 409)
        self.api("manager", "GET", self.project)

    def test_dispute_correction_and_frozen_csv(self):
        for who, assignment, label in zip(("alice", "bao"), self.assign(), self.labels):
            self.api(who, "POST", self.image + "/annotations", 204,
                     json={"assignment_id": assignment, "label_id": label})
        queue = self.dataset + "/reviews"
        case = self.api("reviewer", "GET", queue)[0]
        self.assertEqual(len(self.api("manager", "GET", queue)), 1)
        self.api("bao", "GET", queue, 403)
        self.assertEqual((case["image_no"], case["case_no"], case["case_type"]), (1, 1, "DISPUTE"))
        versions = self.dataset + "/versions"
        for index, label in enumerate(self.labels, 1):
            self.api("reviewer", "POST", f"{self.image}/reviews/{index}/resolve", 204,
                     json={"label_id": label, "reason": "Inspected source"})
            self.assertEqual(self.api("manager", "GET", self.dataset + "/images")[0]["approved_label_id"], label)
            self.assertEqual(self.api("manager", "POST", versions, 201)["version_no"], index)
            if index == 1:
                original = self.api("manager", "GET", versions + "/1/csv")
                self.api("alice", "POST", self.image + "/corrections", 403, json={"reason": "Check"})
                self.api("reviewer", "POST", self.image + "/corrections", 204, json={"reason": "Check"})
                self.assertEqual(self.api("reviewer", "GET", queue)[0]["previous_label_id"], label)
        self.assertEqual(original, self.api("manager", "GET", versions + "/1/csv"))
        self.assertNotEqual(original, self.api("manager", "GET", versions + "/2/csv"))
        diff = self.api("manager", "GET", versions + "/compare?before=1&after=2")
        self.assertEqual(diff[0]["after"]["source"], "CORRECTION")
        self.assertEqual(self.api("manager", "GET", versions)[0]["image_count"], 1)
        report = self.api("manager", "GET", self.project + "/analytics")
        self.assertEqual((report["approved"], report["agreement_rate"]), (1, 0))
        self.assertEqual(report["confused_pairs"][0]["count"], 1)

    def test_reference_and_replacement(self):
        self.api("manager", "POST", self.dataset + "/images/999/reference", 404,
                 json={"verified_label_id": self.labels[0]})
        self.api("manager", "POST", self.image + "/reference", 204, json={"verified_label_id": self.labels[0]})
        self.assertEqual(self.api("manager", "GET", self.dataset + "/references"),
                         [{"dataset_id": int(self.dataset.split("/")[-1]), "image_no": 1, "verified_label_id": self.labels[0]}])
        self.api("alice", "GET", self.dataset + "/references", 403)
        self.api("reviewer", "GET", self.dataset + "/references", 403)
        first, second = self.assign()
        self.api("manager", "POST", f"{self.image}/assignments/{second}/cancel", 204, json={"reason": "Absent"})
        self.api("manager", "POST", self.image + "/reassign", 204,
                 json={"slot_no": 2, "replacement_annotator": 3, "reason": "Available"})
        task = self.api("bao", "GET", self.dataset + "/tasks")[0]
        self.assertNotIn("verified_label_id", task)
        self.assertNotEqual(task["assignment_id"], second)
        for who, assignment in [("alice", first), ("bao", task["assignment_id"])]:
            self.api(who, "POST", self.image + "/annotations", 204,
                     json={"assignment_id": assignment, "label_id": self.labels[0]})
        self.api("manager", "POST", self.dataset + "/versions", 201)
        self.assertEqual(self.api("manager", "GET", self.dataset + "/versions")[0]["image_count"], 0)
        report = self.api("manager", "GET", self.project + "/analytics")
        self.assertEqual(report["reference_results"][0]["correct"], 1)
        self.assertIsNone(report["agreement_rate"])

    def test_sole_manager_protection(self):
        # manager (uid 1) is the sole active manager of self.project
        self.api("manager", "DELETE", f"{self.project}/members/1", 409)
        self.api("manager", "PUT", f"{self.project}/members/1", 409, json={"project_role": "REVIEWER"})

        # Create second and third users; make second the sole active manager of a dedicated project
        second = self.api("manager", "POST", "/users", 201,
                          json={"email": f"mgr2-{uuid4().hex[:6]}@example.test", "password": secrets.token_urlsafe(16)})
        third = self.api("manager", "POST", "/users", 201,
                         json={"email": f"mgr3-{uuid4().hex[:6]}@example.test", "password": secrets.token_urlsafe(16)})
        self.api("manager", "PUT", f"/users/{third['user_id']}/status", 204, json={"is_active": False})

        other = self.api("manager", "POST", "/projects", 201, json={"name": "Protected", "audit_rate": 0})
        other_path = f"/projects/{other['project_id']}"
        self.api("manager", "PUT", f"{other_path}/members/{second['user_id']}", 204,
                 json={"project_role": "MANAGER"})
        self.api("manager", "DELETE", f"{other_path}/members/1", 204)

        # Adding an INACTIVE manager does not satisfy the active-manager requirement
        self.api("manager", "PUT", f"{other_path}/members/{third['user_id']}", 204,
                 json={"project_role": "MANAGER"})
        self.api("manager", "DELETE", f"{other_path}/members/{second['user_id']}", 409)
        self.api("manager", "PUT", f"{other_path}/members/{second['user_id']}", 409,
                 json={"project_role": "REVIEWER"})
        resp = self.client.put(f"/api/users/{second['user_id']}/status", headers=self.headers["manager"],
                               json={"is_active": False})
        self.assertEqual(resp.status_code, 409)
        self.assertIn("Assign another active manager", resp.json()["detail"])

        # Activating the third manager allows deactivating the second, and then protects the third
        self.api("manager", "PUT", f"/users/{third['user_id']}/status", 204, json={"is_active": True})
        self.api("manager", "PUT", f"/users/{second['user_id']}/status", 204, json={"is_active": False})
        self.api("manager", "DELETE", f"{other_path}/members/{third['user_id']}", 409)
        self.api("manager", "PUT", f"{other_path}/members/{third['user_id']}", 409,
                 json={"project_role": "ANNOTATOR"})

    def test_password_is_encrypted_and_disabled_account_cannot_sign_in(self):
        from backend.db import connect, execute, rows
        email, password = f"enc-{uuid4().hex[:8]}@example.test", secrets.token_urlsafe(16)
        self.api("manager", "POST", "/users", 201, json={"email": email, "password": password})
        with connect() as db:
            row = rows(db, "SELECT password_hash, password_iv FROM AppUser WHERE email=%s", (email,))[0]
            self.assertNotIn(b"argon2", bytes(row["password_hash"]))
            self.assertEqual(len(row["password_iv"]), 16)
            off = f"off-{uuid4().hex[:8]}@example.test"
            execute(db, "INSERT INTO AppUser(email,password_hash) VALUES(%s,'!')", (off,))
        ok = self.client.post("/api/auth/token", data={"username": email, "password": password})
        self.assertEqual(ok.status_code, 200)
        denied = self.client.post("/api/auth/token", data={"username": off, "password": "!"})
        self.assertEqual(denied.status_code, 401)

    def test_setup_encrypts_hashes_left_by_the_upgrade(self):
        from backend.auth import passwords
        from backend.setup_dev import encrypt_existing_hashes
        import mysql.connector
        email, password = f"old-{uuid4().hex[:8]}@example.test", secrets.token_urlsafe(16)
        admin = mysql.connector.connect(
            host=os.environ["LF_TEST_HOST"], port=int(os.getenv("LF_TEST_PORT", "3306")),
            user=os.environ["LF_TEST_USER"], password=os.getenv("LF_TEST_PASSWORD", ""),
            database=os.environ["LF_DB_NAME"], autocommit=True)
        with admin, admin.cursor() as cur:
            cur.execute("INSERT INTO AppUser(email,password_hash) VALUES(%s,%s)",
                        (email, passwords.hash(password)))
            form = {"username": email, "password": password}
            self.assertEqual(self.client.post("/api/auth/token", data=form).status_code, 401)
            self.assertEqual(encrypt_existing_hashes(cur, os.environ["LF_ENC_KEY"]), 1)
            self.assertEqual(encrypt_existing_hashes(cur, os.environ["LF_ENC_KEY"]), 0)
            self.assertEqual(self.client.post("/api/auth/token", data=form).status_code, 200)

    def test_trends_and_audit_actor(self):
        for who, assignment in zip(("alice", "bao"), self.assign()):
            self.api(who, "POST", self.image + "/annotations", 204,
                     json={"assignment_id": assignment, "label_id": self.labels[0]})
        for granularity, length in (("day", 10), ("month", 7), ("year", 4)):
            point, = self.api("manager", "GET", f"{self.project}/analytics/trends?granularity={granularity}")
            self.assertEqual(len(point["period"]), length)
            self.assertEqual((point["initial_approvals"], point["cumulative_approvals"],
                              point["previous_approvals"]), (1, 1, None))
        self.api("manager", "GET", self.project + "/analytics/trends?granularity=week", 422)
        self.api("alice", "GET", self.project + "/analytics/trends", 403)
        grants = [e for e in self.api("manager", "GET", "/audit?limit=200") if e["action"] == "MEMBER_GRANTED"]
        self.assertEqual(grants[0]["actor_id"], 1)

    def test_search_and_sort(self):
        for name in ("zeta_1", "Alpha%", "beta"):
            self.api("manager", "POST", self.project + "/datasets", 201, json={"name": name})
        path = self.project + "/datasets"
        names = lambda query: [d["name"] for d in self.api("manager", "GET", path + query)]
        self.assertEqual(names("?sort=name"), ["Alpha%", "beta", "Images", "zeta_1"])
        self.assertEqual(names("?sort=name&order=desc")[0], "zeta_1")
        self.assertEqual(names("?q=ALPHA"), ["Alpha%"])
        self.assertEqual(names("?q=%25"), ["Alpha%"])   # a literal percent sign, not a wildcard
        self.assertEqual(names("?q=_"), ["zeta_1"])
        self.assertEqual(len(self.api("manager", "GET", self.dataset + "/images?q=%231")), 1)
        self.assertEqual(self.api("manager", "GET", self.dataset + "/images?q=%23"), [])
        self.assertEqual(names("?q=' OR '1'='1"), [])
        self.api("manager", "GET", path + "?sort=name;DROP", 422)
        self.api("manager", "GET", path + "?order=sideways", 422)
        for url in ("/projects?q=sig&sort=name", "/admin/projects?q=sig&sort=status",
                    "/users?q=alice&sort=email", self.project + "/labels?q=a&sort=label_name",
                    self.dataset + "/images?q=1&sort=workflow_status",
                    self.dataset + "/reviews?q=audit&sort=case_type&order=desc"):
            self.api("manager", "GET", url)

    def test_update_requires_state_and_label_names_are_safe(self):
        labels = self.project + "/labels"
        one = f"{labels}/{self.labels[0]}"
        self.api("manager", "PUT", one, json={"label_name": "A", "is_active": False})
        self.api("manager", "PUT", one, 422, json={"label_name": "A"})
        self.api("manager", "PUT", self.project, 422, json={"name": "Signs", "audit_rate": 0})
        self.api("manager", "PUT", self.dataset, 422, json={"name": "Images"})
        for name in ("=1+1", "+x", "-x", "@x", "\t=x", "\tNo parking", "\rNo parking"):
            self.api("manager", "POST", labels, 422, json={"label_name": name})
        for name in ("\tNo parking", "\rNo parking"):
            self.api("manager", "PUT", one, 422, json={"label_name": name, "is_active": True})
        self.api("manager", "POST", labels, 201, json={"label_name": "No-parking"})

    def test_archived_publish_is_a_conflict(self):
        self.api("manager", "PUT", self.dataset, json={"name": "Images", "status": "ARCHIVED"})
        self.api("manager", "POST", self.dataset + "/versions", 409)
        self.api("outsider", "POST", self.dataset + "/versions", 403)

    def test_login_is_rate_limited(self):
        form = {"username": f"nobody-{uuid4().hex}@example.test", "password": "wrong"}
        codes = [self.client.post("/api/auth/token", data=form).status_code for _ in range(7)]
        self.assertEqual(codes, [401] * 5 + [429] * 2)

    def test_reviewer_cannot_reopen_own_annotation(self):
        for who, assignment in zip(("alice", "bao"), self.assign()):
            self.api(who, "POST", self.image + "/annotations", 204,
                     json={"assignment_id": assignment, "label_id": self.labels[0]})
        self.assertEqual(self.api("manager", "GET", self.dataset + "/images")[0]["workflow_status"], "APPROVED")

        # Promote alice (uid 2) to REVIEWER; she still cannot reopen an image she annotated
        self.api("manager", "PUT", f"{self.project}/members/2", 204, json={"project_role": "REVIEWER"})
        resp = self.client.post(f"/api{self.image}/corrections", headers=self.headers["alice"],
                                json={"reason": "Recheck own submission"})
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(resp.json()["detail"], "Annotators cannot review their own submissions")
        self.assertEqual(self.api("manager", "GET", self.dataset + "/images")[0]["workflow_status"], "APPROVED")

        # Independent reviewer (uid 4) can reopen; alice still cannot view or resolve that case
        self.api("reviewer", "POST", self.image + "/corrections", 204, json={"reason": "Independent check"})
        self.assertEqual(self.api("alice", "GET", self.dataset + "/reviews"), [])
        self.api("alice", "POST", f"{self.image}/reviews/1/resolve", 403,
                 json={"label_id": self.labels[1], "reason": "Self resolve attempt"})
        self.api("reviewer", "POST", f"{self.image}/reviews/1/resolve", 204,
                 json={"label_id": self.labels[1], "reason": "Corrected independently"})
