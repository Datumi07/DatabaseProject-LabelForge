"""Publish, export and compare LabelForge releases using MySQL Connector/Python."""

from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256


@dataclass(frozen=True)
class Decision:
    revision_no: int
    label: str
    source: str


@dataclass(frozen=True)
class Change:
    image_no: int
    kind: str
    before: Decision | None
    after: Decision | None


def serialize_csv(dataset_id: int, rows) -> bytes:
    """Rows contain (image_no, raw SHA-256, revision_no, label)."""
    result = bytearray(b"dataset_id,image_no,image_sha256,revision_no,label\n")
    for image_no, digest, revision_no, label in sorted(rows, key=lambda row: row[0]):
        escaped = label.replace('"', '""')
        line = f'{dataset_id},{image_no},{digest.hex()},{revision_no},"{escaped}"\n'
        result.extend(line.encode("utf-8"))
    return bytes(result)


@contextmanager
def _transaction(connection):
    """Use an idle connection and hold the manager grant until commit."""
    connection.start_transaction(isolation_level="REPEATABLE READ")
    try:
        with connection.cursor(prepared=True) as cursor:
            yield cursor
        connection.commit()
    except BaseException:
        connection.rollback()
        raise


def _require_manager(cursor, dataset_id, actor_id):
    cursor.execute(
        """
        SELECT 1 FROM Dataset d
        JOIN ProjectMember m USING (project_id)
        JOIN AppUser u USING (user_id)
        WHERE d.dataset_id = %s AND u.user_id = %s AND u.is_active = 1
          AND m.project_role = 'MANAGER'
        FOR SHARE
        """,
        (dataset_id, actor_id),
    )
    if cursor.fetchone() is None:
        raise PermissionError("Manager access to this dataset is required")


_ELIGIBLE = """
    SELECT r.image_no, r.revision_no, l.label_name
    FROM LabelRevision r
    JOIN Image i USING (dataset_id, image_no)
    JOIN Label l USING (label_id)
    WHERE r.dataset_id = %s AND r.revision_no = i.last_revision_no
      AND NOT EXISTS (
          SELECT 1 FROM ReferenceItem ref
          WHERE ref.dataset_id = r.dataset_id AND ref.image_no = r.image_no
      )
      AND NOT EXISTS (
          SELECT 1 FROM ReviewCase c
          WHERE c.dataset_id = r.dataset_id AND c.image_no = r.image_no AND c.open_marker = 1
      )
      AND 2 = (
          SELECT COUNT(*) FROM Assignment a JOIN Annotation n USING (assignment_id)
          WHERE a.dataset_id = r.dataset_id AND a.image_no = r.image_no AND a.live_marker = 1
      )
"""


def _csv_for_version(cursor, dataset_id, version_no):
    cursor.execute(
        """
        SELECT v.image_no, i.file_sha256, v.revision_no, v.exported_label
        FROM VersionItem v JOIN Image i USING (dataset_id, image_no)
        WHERE v.dataset_id = %s AND v.version_no = %s
        """,
        (dataset_id, version_no),
    )
    return serialize_csv(dataset_id, cursor.fetchall())


def publish_version(connection, dataset_id: int, actor_id: int) -> int:
    """Commit an exact snapshot. Expose the allocated version only after commit."""
    from mysql.connector import Error

    with _transaction(connection) as cursor:
        try:
            cursor.execute("CALL sp_begin_version(%s, %s)", (dataset_id, actor_id))
        except Error as error:
            if error.errno == 30001:
                raise PermissionError("Active dataset manager required") from error
            raise
        version_no = cursor.fetchone()[0]
        cursor.nextset()  # Consume the final status result of CALL.
        cursor.execute(_ELIGIBLE, (dataset_id,))
        candidates = cursor.fetchall()
        if candidates:
            cursor.executemany(
                """
                INSERT INTO VersionItem
                    (dataset_id, version_no, image_no, revision_no, exported_label)
                VALUES (%s, %s, %s, %s, %s)
                """,
                [(dataset_id, version_no, *row) for row in candidates],
            )
        digest = sha256(_csv_for_version(cursor, dataset_id, version_no)).digest()
        cursor.execute(
            """
            UPDATE DatasetVersion SET published_at = UTC_TIMESTAMP(6), csv_sha256 = %s
            WHERE dataset_id = %s AND version_no = %s
            """,
            (digest, dataset_id, version_no),
        )
    return version_no


def _published_digest(cursor, dataset_id, version_no):
    cursor.execute(
        """
        SELECT csv_sha256 FROM DatasetVersion
        WHERE dataset_id = %s AND version_no = %s AND published_at IS NOT NULL
        """,
        (dataset_id, version_no),
    )
    header = cursor.fetchone()
    if header is None:
        raise LookupError("Published version not found")
    return header[0]


def export_version(connection, dataset_id: int, version_no: int, actor_id: int) -> bytes:
    with _transaction(connection) as cursor:
        _require_manager(cursor, dataset_id, actor_id)
        expected = _published_digest(cursor, dataset_id, version_no)
        data = _csv_for_version(cursor, dataset_id, version_no)
        if sha256(data).digest() != expected:
            raise ValueError("CSV checksum mismatch")
    return data


def _decisions(cursor, dataset_id, version_no):
    _published_digest(cursor, dataset_id, version_no)
    cursor.execute(
        """
        SELECT image_no, revision_no, exported_label, decision_source
        FROM PublishedDecision WHERE dataset_id = %s AND version_no = %s
        """,
        (dataset_id, version_no),
    )
    return {
        image: Decision(revision, label, source)
        for image, revision, label, source in cursor.fetchall()
    }


def compare_versions(connection, dataset_id: int, before: int, after: int, actor_id: int) -> list[Change]:
    with _transaction(connection) as cursor:
        _require_manager(cursor, dataset_id, actor_id)
        old = _decisions(cursor, dataset_id, before)
        new = _decisions(cursor, dataset_id, after)
    changes = []
    for image in sorted(old.keys() | new.keys()):
        if image not in old:
            changes.append(Change(image, "ADDED", None, new[image]))
        elif image not in new:
            changes.append(Change(image, "REMOVED", old[image], None))
        elif old[image] != new[image]:
            changes.append(Change(image, "CHANGED", old[image], new[image]))
    return changes
