"""Fresh schema per test class, fresh dataset per test case."""
import os
import unittest
from pathlib import Path
from uuid import uuid4


@unittest.skipUnless(os.getenv("LF_TEST_HOST"), "Set LF_TEST_HOST to run MySQL integration tests")
class MySQLFixture(unittest.TestCase):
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
        self.new_dataset()

    def new_dataset(self):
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
