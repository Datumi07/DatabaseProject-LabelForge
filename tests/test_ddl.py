"""Direct SQL tests for MySQL 8, isolated from HTTP and application validation."""
from tests.mysql_fixture import MySQLFixture


class ConstraintTests(MySQLFixture):
    def reject(self, number, message, sql, params=()):
        with self.assertRaises(self.driver.Error) as failure:
            self.cursor.execute(sql, params)
        error = failure.exception
        self.assertEqual(error.errno, number, str(error))
        self.assertIn(message.lower(), error.msg.lower())
        if number == 1644:
            self.assertEqual(error.sqlstate, "45000")

    def test_email_case_insensitive(self):
        self.reject(1062, "email", "INSERT INTO AppUser(email,password_hash) "
                    "VALUES('MANAGER@example.com','x')")

    def test_project_rate(self):
        self.reject(3819, "project_chk", "INSERT INTO Project(name,audit_rate) VALUES('Bad',1.01)")

    def test_missing_project(self):
        self.reject(1452, "project_id", "INSERT INTO Dataset(project_id,name) VALUES(99999,'Missing')")

    def test_label_scope(self):
        # Both projects already have 'No parking'. It must be unique within project 1.
        self.reject(1062, "project_id", "INSERT INTO Label(project_id,label_name) VALUES(1,'NO PARKING')")

    def test_live_slots(self):
        sql = "INSERT INTO Assignment(dataset_id,image_no,slot_no,annotator_id,assigned_by) VALUES(%s,1,%s,%s,1)"
        self.cursor.execute(sql, (self.dataset, 1, 2))
        self.reject(1062, "dataset_id", sql, (self.dataset, 1, 3))
        self.reject(1062, "dataset_id", sql, (self.dataset, 2, 2))
        self.cursor.execute(sql, (self.dataset, 2, 3))
        self.cursor.execute("SELECT slot_no,annotator_id FROM Assignment WHERE dataset_id=%s ORDER BY slot_no",
                            (self.dataset,))
        self.assertEqual(self.cursor.fetchall(), [(1, 2), (2, 3)])

    def test_annotation_owner_project(self):
        (a,), _ = self.assign()
        sql = "INSERT INTO Annotation(assignment_id,label_id) VALUES(%s,%s)"
        self.reject(1644, "active label in the dataset project", sql, (a, 2))
        self.cursor.execute(sql, (a, 1))

    def test_single_vote(self):
        (a,), _ = self.assign()
        sql = "INSERT INTO Annotation(assignment_id,label_id) VALUES(%s,%s)"
        self.cursor.execute(sql, (a, 1))
        self.reject(1062, "PRIMARY", sql, (a, 3))
        self.cursor.execute("SELECT label_id FROM Annotation WHERE assignment_id=%s", (a,))
        self.assertEqual(self.cursor.fetchall(), [(1,)])

    def test_cancellation_after_vote(self):
        (a,), _ = self.assign()
        self.cursor.execute("INSERT INTO Annotation(assignment_id,label_id) VALUES(%s,1)", (a,))
        self.reject(1644, "pending assignment", "UPDATE Assignment SET cancelled_at=UTC_TIMESTAMP(6), "
                    "cancelled_by=1,cancel_reason='late' WHERE assignment_id=%s", (a,))

    def test_cancelled_assignment(self):
        (a,), _ = self.assign()
        self.cursor.execute("UPDATE Assignment SET cancelled_at=UTC_TIMESTAMP(6),cancelled_by=1,"
                            "cancel_reason='away' WHERE assignment_id=%s", (a,))
        self.reject(1644, "live assignment", "INSERT INTO Annotation(assignment_id,label_id) VALUES(%s,1)", (a,))

    def test_image_number(self):
        self.reject(1644, "Omit image_no", "INSERT INTO Image(dataset_id,image_no,file_path,file_sha256) "
                    "VALUES(%s,99,'new.png',%s)", (self.dataset, bytes(32)))
        self.add_image()
        self.cursor.execute("SELECT last_image_no FROM Dataset WHERE dataset_id=%s", (self.dataset,))
        self.assertEqual(self.cursor.fetchone(), (2,))

    def version(self, sealed=False):
        self.approve()
        self.add_image()  # image 2 has no revision
        self.cursor.execute("INSERT INTO DatasetVersion(dataset_id,published_by) VALUES(%s,1)", (self.dataset,))
        self.cursor.execute("INSERT INTO VersionItem VALUES(%s,1,1,1,'No parking')", (self.dataset,))
        if sealed:
            self.cursor.execute("UPDATE DatasetVersion SET published_at=UTC_TIMESTAMP(6),csv_sha256=%s "
                                "WHERE dataset_id=%s", (bytes(32), self.dataset))

    def check_item(self):
        self.cursor.execute("SELECT image_no,revision_no,exported_label FROM VersionItem WHERE dataset_id=%s",
                            (self.dataset,))
        self.assertEqual(self.cursor.fetchall(), [(1, 1, "No parking")])

    def test_version_item_key(self):
        self.version()
        self.reject(1062, "PRIMARY", "INSERT INTO VersionItem VALUES(%s,1,1,1,'Duplicate')", (self.dataset,))
        self.check_item()

    def test_revision_from_other_image(self):
        self.version()
        self.reject(1452, "LabelRevision", "INSERT INTO VersionItem VALUES(%s,1,2,1,'Wrong image')", (self.dataset,))
        self.check_item()

    def test_sealed_insert(self):
        self.version(sealed=True)
        self.reject(1644, "unsealed version", "INSERT INTO VersionItem VALUES(%s,1,1,1,'Late')", (self.dataset,))
        self.check_item()

    def test_item_update(self):
        self.version(sealed=True)
        self.reject(1644, "VersionItem history forbids UPDATE",
                    "UPDATE VersionItem SET exported_label='Changed' WHERE dataset_id=%s", (self.dataset,))
        self.check_item()

    def test_item_delete(self):
        self.version(sealed=True)
        self.reject(1644, "VersionItem history forbids DELETE",
                    "DELETE FROM VersionItem WHERE dataset_id=%s", (self.dataset,))
        self.check_item()

    def test_reseal(self):
        self.version(sealed=True)
        self.reject(1644, "single version seal", "UPDATE DatasetVersion SET csv_sha256=%s WHERE dataset_id=%s",
                    (bytes(range(32)), self.dataset))
        self.cursor.execute("SELECT csv_sha256 FROM DatasetVersion WHERE dataset_id=%s", (self.dataset,))
        self.assertEqual(self.cursor.fetchone(), (bytes(32),))
