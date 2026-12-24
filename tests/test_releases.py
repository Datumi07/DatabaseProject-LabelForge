"""Run with unittest discovery. Set LF_TEST_HOST to enable isolated MySQL tests."""

import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from backend.releases import Change, Decision, compare_versions, export_version, publish_version, serialize_csv


class CsvTests(unittest.TestCase):
    def test_exact_bytes(self):
        rows = [
            (10, bytes(32), 1, 'Biển, "A"\r\nB'),
            (2, bytes.fromhex("af" * 32), 3, " No parking "),
        ]
        header = b"dataset_id,image_no,image_sha256,revision_no,label\n"
        self.assertEqual(serialize_csv(7, []), header)
        expected = (
            header
            + b"7,2," + b"af" * 32 + b',3," No parking "\n'
            + b"7,10," + b"00" * 32 + ',1,"Biển, ""A""\r\nB"\n'.encode()
        )
        self.assertEqual(serialize_csv(7, rows), expected)


@unittest.skipUnless(os.getenv("LF_TEST_HOST"), "Set LF_TEST_HOST to run MySQL integration tests")
class DatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import mysql.connector

        cls.driver = mysql.connector
        cls.config = dict(
            host=os.environ["LF_TEST_HOST"],
            port=int(os.getenv("LF_TEST_PORT", "3306")),
            user=os.environ["LF_TEST_USER"],
            password=os.getenv("LF_TEST_PASSWORD", ""),
            charset="utf8mb4",
            autocommit=True,
        )
        cls.db = cls.driver.connect(**cls.config)
        cls.addClassCleanup(cls.db.close)
        cls.cursor = cls.db.cursor()
        cls.addClassCleanup(cls.cursor.close)
        database = "lf_test_" + uuid4().hex
        cls.cursor.execute(f"CREATE DATABASE {database}")
        cls.addClassCleanup(cls.cursor.execute, f"DROP DATABASE {database}")
        cls.config["database"] = database
        cls.db.database = database
        schema = Path(__file__).resolve().parents[1] / "database" / "schema.sql"
        cls.cursor.execute(schema.read_text(encoding="utf-8"))
        while cls.cursor.nextset():
            pass
        cls.cursor.execute("""
            INSERT INTO AppUser (email,password_hash) VALUES
            ('manager@example.com','x'),('a@example.com','x'),('b@example.com','x'),('review@example.com','x')
        """)
        cls.cursor.execute("INSERT INTO Project (name,audit_rate) VALUES ('A',0),('B',0)")
        cls.cursor.execute("""
            INSERT INTO ProjectMember VALUES
            (1,1,'MANAGER'),(1,2,'ANNOTATOR'),(1,3,'ANNOTATOR'),(1,4,'REVIEWER')
        """)
        cls.cursor.execute("""
            INSERT INTO Label (project_id,label_name) VALUES
            (1,'No parking'),(2,'No parking'),(1,'No stopping')
        """)

    def setUp(self):
        self.cursor.execute("INSERT INTO Dataset (project_id,name) VALUES (1,'Signs')")
        self.dataset = self.cursor.lastrowid
        self.add_image()

    def add_image(self):
        self.cursor.execute(
            "INSERT INTO Image (dataset_id,file_path,file_sha256) VALUES (%s,'sign.png',%s)",
            (self.dataset, bytes(range(32))),
        )

    def assign(self):
        self.cursor.execute("""
            INSERT INTO Assignment (dataset_id,image_no,slot_no,annotator_id,assigned_by)
            VALUES (%s,1,1,2,1),(%s,1,2,3,1)
        """, (self.dataset, self.dataset))
        self.cursor.execute(
            "SELECT assignment_id FROM Assignment WHERE dataset_id=%s ORDER BY slot_no",
            (self.dataset,),
        )
        return self.cursor.fetchall()

    def approve(self):
        self.cursor.executemany(
            "INSERT INTO Annotation (assignment_id,label_id) VALUES (%s,1)", self.assign()
        )
        self.cursor.execute(
            "INSERT INTO LabelRevision (dataset_id,image_no,label_id) VALUES (%s,1,1)",
            (self.dataset,),
        )

    def open_case(self, case_type):
        self.cursor.execute("""
            INSERT INTO ReviewCase (dataset_id,image_no,case_type) VALUES (%s,1,%s)
        """, (self.dataset, case_type))

    def resolve(self, label_id):
        self.cursor.execute("""
            UPDATE ReviewCase SET reviewer_id=4,resolved_at=UTC_TIMESTAMP(6),decision_reason='Verified sign'
            WHERE dataset_id=%s AND image_no=1 AND case_no=1
        """, (self.dataset,))
        self.cursor.execute("""
            INSERT INTO LabelRevision (dataset_id,image_no,label_id,case_no) VALUES (%s,1,%s,1)
        """, (self.dataset, label_id))

    def test_review_queue_index(self):
        self.cursor.execute("""
            SELECT COLUMN_NAME FROM information_schema.STATISTICS
            WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='ReviewCase' AND INDEX_NAME='review_queue'
            ORDER BY SEQ_IN_INDEX
        """)
        self.assertEqual([r[0] for r in self.cursor.fetchall()],
                         ["dataset_id", "open_marker", "opened_at", "image_no", "case_no"])

    def test_binary_credentials_and_account_audit(self):
        from backend.db import audited_transaction

        self.cursor.execute("INSERT INTO AppUser(email,password_hash) VALUES('locked@example.com','!')")
        self.cursor.execute("SELECT password_hash,password_iv FROM AppUser "
                            "WHERE email IN ('locked@example.com','manager@example.com') ORDER BY email")
        self.assertEqual(self.cursor.fetchall(), [(b'!', None), (b'x', None)])
        digest, iv = bytes(range(255)), bytes(range(16))
        with audited_transaction(self.db, 1):
            self.cursor.execute("INSERT INTO AppUser(email,password_hash,password_iv) VALUES(%s,%s,%s)",
                                ("binary@example.com", digest, iv))
            uid = self.cursor.lastrowid
            self.cursor.execute("SELECT password_hash,password_iv FROM AppUser WHERE user_id=%s", (uid,))
            self.assertEqual(self.cursor.fetchall(), [(digest, iv)])
            self.cursor.execute("UPDATE AppUser SET password_hash='x',password_iv=NULL WHERE user_id=%s", (uid,))
            self.cursor.execute("UPDATE AppUser SET is_active=1 WHERE user_id=%s", (uid,))
            self.cursor.execute("UPDATE AppUser SET is_active=0 WHERE user_id=%s", (uid,))
            self.cursor.execute("UPDATE AppUser SET is_active=1 WHERE user_id=%s", (uid,))
        self.cursor.execute("SELECT actor_id,action,detail FROM AuditLog WHERE entity_type='AppUser' "
                            "AND entity_key=%s ORDER BY log_id", (str(uid),))
        self.assertEqual(self.cursor.fetchall(), [
            (1, "USER_CREATED", "is_active=1"),
            (1, "USER_DEACTIVATED", "is_active=0"),
            (1, "USER_ACTIVATED", "is_active=1"),
        ])
        self.cursor.execute("SELECT @lf_actor")
        self.assertEqual(self.cursor.fetchall(), [(None,)])
        with self.assertRaises(RuntimeError), audited_transaction(self.db, 2):
            raise RuntimeError("abort")
        self.cursor.execute("SELECT @lf_actor")
        self.assertEqual(self.cursor.fetchall(), [(None,)])

    def test_daily_approvals_by_project_and_utc_day(self):
        # Reuse image 1 in each dataset. Only one dataset has a hidden reference.
        for project, label, reference in [(1, 1, False), (1, 1, False), (1, 1, True), (2, 2, False)]:
            self.cursor.execute("INSERT INTO Dataset(project_id,name) VALUES(%s,'Daily')", (project,))
            self.dataset = self.cursor.lastrowid
            self.add_image()
            if reference:
                self.cursor.execute("INSERT INTO ReferenceItem VALUES(%s,1,%s)", (self.dataset, label))
            for case_no, approved in enumerate(("2025-02-01 23:59:59", "2025-02-02 00:00:00",
                                                "2025-02-02 01:00:00"), 1):
                self.cursor.execute("""
                    INSERT INTO ReviewCase(dataset_id,image_no,case_type,opened_at)
                    VALUES(%s,1,%s,%s)
                """, (self.dataset, "DISPUTE" if case_no == 1 else "CORRECTION", approved))
                self.cursor.execute("""
                    UPDATE ReviewCase SET reviewer_id=4,resolved_at=%s,decision_reason='Verified'
                    WHERE dataset_id=%s AND image_no=1 AND case_no=%s
                """, (approved, self.dataset, case_no))
                self.cursor.execute("""
                    INSERT INTO LabelRevision(dataset_id,image_no,label_id,case_no,approved_at)
                    VALUES(%s,1,%s,%s,%s)
                """, (self.dataset, label, case_no, approved))
        self.cursor.execute("""
            SELECT project_id,DATE_FORMAT(activity_date,'%Y-%m-%d'),initial_approvals,corrections
            FROM DailyProjectApproval WHERE activity_date BETWEEN '2025-02-01' AND '2025-02-02'
            ORDER BY project_id,activity_date
        """)
        self.assertEqual(self.cursor.fetchall(), [
            (1, "2025-02-01", 2, 0), (1, "2025-02-02", 0, 4),
            (2, "2025-02-01", 1, 0), (2, "2025-02-02", 0, 2),
        ])

    def test_cross_project_reference(self):
        with self.assertRaisesRegex(self.driver.Error, "active label in the dataset project"):
            self.cursor.execute("INSERT INTO ReferenceItem VALUES (%s,1,2)", (self.dataset,))
        self.cursor.execute("INSERT INTO ReferenceItem VALUES (%s,1,1)", (self.dataset,))

    def test_cross_project_annotation(self):
        assignment = self.assign()[0]
        with self.assertRaisesRegex(self.driver.Error, "active label in the dataset project"):
            self.cursor.execute("INSERT INTO Annotation (assignment_id,label_id) VALUES (%s,2)", assignment)
        self.cursor.execute("INSERT INTO Annotation (assignment_id,label_id) VALUES (%s,1)", assignment)

    def test_cross_project_approval(self):
        with self.assertRaisesRegex(self.driver.Error, "active label in the dataset project"):
            self.cursor.execute(
                "INSERT INTO LabelRevision (dataset_id,image_no,label_id) VALUES (%s,1,2)",
                (self.dataset,),
            )
        self.approve()
        with self.assertRaisesRegex(self.driver.Error, "owner"):
            self.cursor.execute("UPDATE Label SET project_id=2 WHERE label_id=1")
        with self.assertRaisesRegex(self.driver.Error, "owner"):
            self.cursor.execute("UPDATE Dataset SET project_id=2 WHERE dataset_id=%s", (self.dataset,))

    def test_cross_project_review_rolls_back(self):
        self.approve()
        self.open_case("CORRECTION")
        self.db.start_transaction()
        try:
            with self.assertRaisesRegex(self.driver.Error, "active label in the dataset project"):
                self.resolve(2)
        finally:
            self.db.rollback()
        version = publish_version(self.db, self.dataset, 1)
        self.assertEqual(export_version(self.db, self.dataset, version, 1), serialize_csv(self.dataset, []))
        self.resolve(3)

    def test_audit_and_catalog_rename(self):
        self.cursor.executemany(
            "INSERT INTO Annotation (assignment_id,label_id) VALUES (%s,1)", self.assign()
        )
        self.open_case("AUDIT")
        self.resolve(1)
        first = publish_version(self.db, self.dataset, 1)
        renamed = 'Biển, "A"\r\nB'
        self.cursor.execute("UPDATE Label SET label_name=%s WHERE label_id=1", (renamed,))
        try:
            second = publish_version(self.db, self.dataset, 1)
        finally:
            self.cursor.execute("UPDATE Label SET label_name='No parking' WHERE label_id=1")
        self.assertEqual(compare_versions(self.db, self.dataset, first, second, 1), [
            Change(1, "CHANGED", Decision(1, "No parking", "AUDIT"), Decision(1, renamed, "AUDIT"))
        ])
        self.assertIn(',1,"Biển, ""A""\r\nB"\n'.encode(), export_version(self.db, self.dataset, second, 1))

    def test_local_number_survives_deletion(self):
        self.cursor.execute("DELETE FROM Image WHERE dataset_id=%s", (self.dataset,))
        self.add_image()
        self.cursor.execute("SELECT image_no FROM Image WHERE dataset_id=%s", (self.dataset,))
        self.assertEqual(self.cursor.fetchall(), [(2,)])
        with self.assertRaisesRegex(self.driver.Error, "Omit image_no"):
            self.cursor.execute(
                "INSERT INTO Image VALUES (%s,1,'other',%s,0,0)", (self.dataset, bytes(32))
            )

    def test_reassignment_and_dispute(self):
        old, retained = self.assign()
        cancel = """
            UPDATE Assignment SET cancelled_at=UTC_TIMESTAMP(6),cancelled_by=1,cancel_reason='Unavailable'
            WHERE assignment_id=%s
        """
        submit = "INSERT INTO Annotation (assignment_id,label_id) VALUES (%s,%s)"
        self.cursor.execute(submit, (*retained, 1))
        with self.assertRaisesRegex(self.driver.Error, "pending assignment"):
            self.cursor.execute(cancel, retained)
        self.cursor.execute(cancel, old)
        with self.assertRaisesRegex(self.driver.Error, "live assignment"):
            self.cursor.execute(submit, (*old, 1))
        self.cursor.execute("""
            INSERT INTO Assignment (dataset_id,image_no,slot_no,annotator_id,assigned_by)
            VALUES (%s,1,1,2,1)
        """, (self.dataset,))
        self.cursor.execute(submit, (self.cursor.lastrowid, 3))
        self.open_case("DISPUTE")
        self.resolve(3)
        version = publish_version(self.db, self.dataset, 1)
        self.cursor.execute("""
            SELECT decision_source FROM PublishedDecision WHERE dataset_id=%s AND version_no=%s
        """, (self.dataset, version))
        self.assertEqual(self.cursor.fetchall(), [("DISPUTE",)])

    def test_publish_compare_and_reexport(self):
        self.approve()
        first = publish_version(self.db, self.dataset, 1)
        original = export_version(self.db, self.dataset, first, 1)
        self.assertIn(b',1,"No parking"\n', original)
        self.cursor.execute("SELECT csv_sha256 FROM DatasetVersion WHERE dataset_id=%s", (self.dataset,))
        self.assertEqual(self.cursor.fetchall(), [(sha256(original).digest(),)])
        self.open_case("CORRECTION")
        self.resolve(3)
        second = publish_version(self.db, self.dataset, 1)
        self.assertEqual((first, second), (1, 2))
        self.assertEqual(compare_versions(self.db, self.dataset, first, second, 1), [
            Change(1, "CHANGED", Decision(1, "No parking", "AUTOMATIC"),
                   Decision(2, "No stopping", "CORRECTION"))
        ])
        self.assertEqual(export_version(self.db, self.dataset, first, 1), original)
        with self.assertRaisesRegex(self.driver.Error, "unsealed"):
            self.cursor.execute("INSERT INTO VersionItem VALUES (%s,1,1,2,'edit')", (self.dataset,))
        with self.assertRaisesRegex(self.driver.Error, "forbids"):
            self.cursor.execute("DELETE FROM VersionItem WHERE dataset_id=%s", (self.dataset,))
        with patch("backend.releases.serialize_csv", return_value=b"changed"):
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                export_version(self.db, self.dataset, first, 1)

    def test_concurrent_publication(self):
        def publish():
            with self.driver.connect(**self.config) as connection:
                return publish_version(connection, self.dataset, 1)

        with ThreadPoolExecutor(max_workers=2) as pool:
            versions = [pool.submit(publish) for _ in range(2)]
            self.assertEqual(sorted(task.result() for task in versions), [1, 2])

    def test_atomic_publication(self):
        with self.assertRaises(PermissionError):
            publish_version(self.db, self.dataset, 2)
        with patch("backend.releases.serialize_csv", side_effect=ValueError("encoding failed")):
            with self.assertRaisesRegex(ValueError, "encoding failed"):
                publish_version(self.db, self.dataset, 1)
        self.cursor.execute("SELECT * FROM DatasetVersion WHERE dataset_id=%s", (self.dataset,))
        self.assertEqual(self.cursor.fetchall(), [])
        empty = publish_version(self.db, self.dataset, 1)
        self.approve()
        full = publish_version(self.db, self.dataset, 1)
        added = compare_versions(self.db, self.dataset, empty, full, 1)
        removed = compare_versions(self.db, self.dataset, full, empty, 1)
        self.assertEqual(added, [Change(1, "ADDED", None, Decision(1, "No parking", "AUTOMATIC"))])
        self.assertEqual(removed, [Change(1, "REMOVED", added[0].after, None)])

    def workflow(self, name, *args, db=None):
        params = (self.dataset, 1, *args)
        with (db or self.db).cursor() as cursor:
            cursor.execute(f"CALL sp_{name}({','.join(['%s']*len(params))})", params)
            while cursor.nextset():
                pass

    def pair_ids(self):
        self.workflow("assign_pair", 1, 2, 3)
        self.cursor.execute("SELECT assignment_id FROM Assignment WHERE dataset_id=%s ORDER BY slot_no",
                            (self.dataset,))
        return [row[0] for row in self.cursor.fetchall()]

    def status(self):
        self.cursor.execute("SELECT workflow_status FROM ImageWorkflow WHERE dataset_id=%s", (self.dataset,))
        return self.cursor.fetchall()[0][0]

    def test_workflow_roles_and_rollback(self):
        with self.assertRaises(self.driver.Error):
            self.workflow("assign_pair", 2, 2, 3)
        a, b = self.pair_ids()
        with self.assertRaises(self.driver.Error):
            self.workflow("reassign", 1, 1, 3, "already occupied")
        with self.assertRaises(self.driver.Error):
            self.workflow("submit_annotation", 3, a, 1)
        self.workflow("submit_annotation", 2, a, 1)
        with self.assertRaises(self.driver.Error):
            self.workflow("submit_annotation", 2, a, 1)
        self.workflow("cancel_assignment", 1, b, "away")
        self.assertEqual(self.status(), "VACANT")
        self.workflow("reassign", 1, 2, 3, "back")
        with self.assertRaises(self.driver.Error):
            self.workflow("submit_annotation", 3, b, 1)
        self.assertEqual(self.status(), "IN_PROGRESS")

    def test_dispute_blocks_direct_automatic_approval(self):
        a, b = self.pair_ids()
        self.workflow("submit_annotation", 2, a, 1)
        self.workflow("submit_annotation", 3, b, 3)
        with self.assertRaisesRegex(self.driver.Error, "matching submissions"):
            self.cursor.execute("INSERT INTO LabelRevision(dataset_id,image_no,label_id) VALUES(%s,1,1)",
                                (self.dataset,))
        with self.assertRaises(self.driver.Error):
            self.workflow("resolve_review", 4, 1, 2, "foreign label")
        self.assertEqual(self.status(), "IN_REVIEW")
        self.workflow("resolve_review", 4, 1, 1, "verified")
        self.workflow("reopen_review", 4, "recheck")
        self.workflow("resolve_review", 4, 2, 3, "corrected")
        self.assertEqual(self.status(), "APPROVED")
        self.cursor.execute("SELECT COUNT(*) FROM AuditLog WHERE entity_key=%s AND action='REVIEW_APPROVED'",
                            (f"{self.dataset}/1",))
        self.assertEqual(self.cursor.fetchall(), [(2,)])

    def race(self, *calls):
        from threading import Barrier
        barrier = Barrier(len(calls))

        def worker(call):
            with self.driver.connect(**self.config) as conn:
                barrier.wait(timeout=10)
                try:
                    self.workflow(*call, db=conn)
                    return True
                except self.driver.Error as exc:
                    if exc.sqlstate != '45000':
                        raise
                    return False

        with ThreadPoolExecutor(len(calls)) as pool:
            return list(pool.map(worker, calls))

    def test_simultaneous_submissions(self):
        a, b = self.pair_ids()
        self.assertTrue(all(self.race(("submit_annotation", 2, a, 1), ("submit_annotation", 3, b, 1))))
        self.assertEqual(self.status(), "APPROVED")
        self.cursor.execute("SELECT revision_no FROM LabelRevision WHERE dataset_id=%s", (self.dataset,))
        self.assertEqual(self.cursor.fetchall(), [(1,)])

    def test_competing_review_decisions(self):
        a, b = self.pair_ids()
        self.workflow("submit_annotation", 2, a, 1)
        self.workflow("submit_annotation", 3, b, 3)
        # Two browser sessions submit different choices for the same open case.
        results = self.race(("resolve_review", 4, 1, 1, "first choice"),
                            ("resolve_review", 4, 1, 3, "second choice"))
        self.assertEqual(sum(results), 1)
        self.assertEqual(self.status(), "APPROVED")
        self.cursor.execute("""
            SELECT r.revision_no, r.label_id, c.decision_reason
            FROM LabelRevision r JOIN ReviewCase c USING (dataset_id, image_no, case_no)
            WHERE r.dataset_id=%s AND r.image_no=1 AND c.case_no=1
        """, (self.dataset,))
        expected = (1, 1, "first choice") if results[0] else (1, 3, "second choice")
        self.assertEqual(self.cursor.fetchall(), [expected])

    def test_submit_cancel_race(self):
        a, _ = self.pair_ids()
        result = self.race(("submit_annotation", 2, a, 1), ("cancel_assignment", 1, a, "away"))
        self.assertEqual(sum(result), 1)
        self.assertEqual(self.status(), "IN_PROGRESS" if result[0] else "VACANT")

    def test_forced_audit(self):
        self.cursor.execute("UPDATE Project SET audit_rate=1 WHERE project_id=1")
        try:
            a, b = self.pair_ids()
            self.workflow("submit_annotation", 2, a, 1)
            self.workflow("submit_annotation", 3, b, 1)
            self.assertEqual(self.status(), "IN_REVIEW")
        finally:
            self.cursor.execute("UPDATE Project SET audit_rate=0 WHERE project_id=1")
