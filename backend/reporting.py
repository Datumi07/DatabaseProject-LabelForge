from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel

from . import releases
from .auth import Actor, access
from .db import DB, connect, one, rows, transaction
from .schemas import Id, Number, Version, VersionKey

router = APIRouter(tags=["Releases and analytics"])
VERSIONS = "/datasets/{dataset_id}/versions"


@contextmanager
def publisher():
    with connect("PUBLISHER") as db:
        try:
            yield db
        except PermissionError as error:
            raise HTTPException(403, "Dataset manager required") from error
        except LookupError as error:
            raise HTTPException(404, "Published version not found") from error


@router.get(VERSIONS)
def versions(dataset_id: Id, db: DB, actor: Actor) -> list[Version]:
    access(db, actor, dataset_id=dataset_id, roles=("MANAGER",))
    return rows(db, """SELECT v.dataset_id,v.version_no,v.published_by,v.published_at,
                              LOWER(HEX(v.csv_sha256)) AS csv_sha256,COUNT(i.image_no) AS image_count
                       FROM DatasetVersion v LEFT JOIN VersionItem i USING(dataset_id,version_no)
                       WHERE v.dataset_id=%s AND v.published_at IS NOT NULL
                       GROUP BY v.dataset_id,v.version_no ORDER BY v.version_no DESC""", (dataset_id,))


@router.post(VERSIONS, status_code=201)
def publish(dataset_id: Id, db: DB, actor: Actor) -> VersionKey:
    """Seal a snapshot of eligible decisions. A release may contain zero images."""
    # Name the archive case for a manager; everyone else still gets the procedure's 403.
    if rows(db, """SELECT 1 FROM Dataset d JOIN Project p USING(project_id)
                   JOIN ProjectMember m USING(project_id)
                   WHERE d.dataset_id=%s AND m.user_id=%s AND m.project_role='MANAGER'
                     AND (d.status='ARCHIVED' OR p.status='ARCHIVED')""", (dataset_id, actor.user_id)):
        raise HTTPException(409, "Dataset or project is archived")
    with publisher() as connection:
        version_no = releases.publish_version(connection, dataset_id, actor.user_id)
    return VersionKey(dataset_id=dataset_id, version_no=version_no)


@router.get(VERSIONS + "/compare")
def compare(dataset_id: Id, before: Number, after: Number, actor: Actor) -> list[releases.Change]:
    with publisher() as db:
        return releases.compare_versions(db, dataset_id, before, after, actor.user_id)


@router.get(VERSIONS + "/{version_no}/csv", response_class=Response,
            responses={200: {"content": {"text/csv": {"schema": {"type": "string"}}}}})
def download_csv(dataset_id: Id, version_no: Number, actor: Actor):
    with publisher() as db:
        try:
            data = releases.export_version(db, dataset_id, version_no, actor.user_id)
        except ValueError as error:
            raise HTTPException(409, "CSV integrity check failed") from error
    return Response(data, media_type="text/csv", headers={
        "Content-Disposition": f'attachment; filename="dataset-{dataset_id}-v{version_no}.csv"'
    })


class Confusion(BaseModel):
    label_a: Id
    label_b: Id
    count: int


class ReferenceResult(BaseModel):
    annotator_id: Id
    evaluated: int
    correct: int


class Analytics(BaseModel):
    images: int
    approved: int
    open_reviews: int
    completed_pairs: int
    agreements: int
    agreement_rate: float | None
    audits_resolved: int
    audit_corrections: int
    confused_pairs: list[Confusion]
    reference_results: list[ReferenceResult]


class TrendPoint(BaseModel):
    period: str
    initial_approvals: int
    corrections: int
    cumulative_approvals: int
    previous_approvals: int | None


PERIODS = {"day": "%Y-%m-%d", "month": "%Y-%m", "year": "%Y"}


@router.get("/projects/{project_id}/analytics/trends")
def trends(project_id: Id, db: DB, actor: Actor,
           granularity: Literal["day", "month", "year"] = "day") -> list[TrendPoint]:
    """UTC periods that had activity. previous_approvals is the preceding period with data."""
    access(db, actor, project_id=project_id, roles=("MANAGER",))
    return rows(db, """
        WITH periods AS (
            SELECT DATE_FORMAT(activity_date, %s) AS period,
                   SUM(initial_approvals) AS initial_approvals, SUM(corrections) AS corrections
            FROM DailyProjectApproval WHERE project_id=%s
            GROUP BY period
        )
        SELECT period, initial_approvals, corrections,
               SUM(initial_approvals) OVER (ORDER BY period) AS cumulative_approvals,
               LAG(initial_approvals) OVER (ORDER BY period) AS previous_approvals
        FROM periods ORDER BY period""", (PERIODS[granularity], project_id))


def utc(value):
    if value and value.tzinfo:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


@router.get("/projects/{project_id}/analytics")
def analytics(project_id: Id, db: DB, actor: Actor, start: datetime | None = None,
              end: datetime | None = None) -> Analytics:
    """Current image/backlog counts. Pair completion, audit decisions and reference submissions
    use the optional UTC interval [start, end). Pair metrics exclude hidden references."""
    start, end = utc(start), utc(end)
    if start and end and start >= end:
        raise HTTPException(422, "End must be after start")
    period = (project_id, start, start, end, end)
    with transaction(db):
        access(db, actor, project_id=project_id, roles=("MANAGER",))
        counts = one(db, """SELECT COUNT(*) AS images,COUNT(IF(workflow_status='APPROVED',1,NULL)) AS approved,
                                   COUNT(IF(workflow_status='IN_REVIEW',1,NULL)) AS open_reviews
                            FROM ImageWorkflow JOIN Dataset USING(dataset_id) WHERE project_id=%s""", (project_id,))
        pairs = rows(db, """
            WITH pairs AS (
                SELECT a.dataset_id,a.image_no,MIN(n.label_id) AS label_a,MAX(n.label_id) AS label_b,
                       MAX(n.submitted_at) AS completed
                FROM Assignment a JOIN Annotation n USING(assignment_id) JOIN Dataset d USING(dataset_id)
                LEFT JOIN ReferenceItem ref USING(dataset_id,image_no)
                WHERE d.project_id=%s AND a.live_marker=1 AND ref.image_no IS NULL
                GROUP BY a.dataset_id,a.image_no HAVING COUNT(*)=2
            )
            SELECT label_a,label_b,COUNT(*) AS count FROM pairs
            WHERE (%s IS NULL OR completed>=%s) AND (%s IS NULL OR completed<%s)
            GROUP BY label_a,label_b ORDER BY count DESC,label_a,label_b""", period)
        audits = one(db, """
            SELECT COUNT(*) AS audits_resolved,COUNT(IF(r.label_id<>n.label_id,1,NULL)) AS audit_corrections
            FROM ReviewCase c JOIN LabelRevision r USING(dataset_id,image_no,case_no)
            JOIN Dataset d USING(dataset_id) JOIN Assignment a USING(dataset_id,image_no)
            JOIN Annotation n USING(assignment_id)
            WHERE d.project_id=%s AND c.case_type='AUDIT' AND a.live_marker=1 AND a.slot_no=1
              AND (%s IS NULL OR c.resolved_at>=%s) AND (%s IS NULL OR c.resolved_at<%s)""", period)
        references = rows(db, """
            SELECT a.annotator_id,COUNT(*) AS evaluated, SUM(n.label_id=ref.verified_label_id) AS correct
            FROM ReferenceItem ref JOIN Assignment a USING(dataset_id,image_no)
            JOIN Annotation n USING(assignment_id) JOIN Dataset d USING(dataset_id)
            WHERE d.project_id=%s AND (%s IS NULL OR n.submitted_at>=%s) AND (%s IS NULL OR n.submitted_at<%s)
            GROUP BY a.annotator_id ORDER BY a.annotator_id""", period)
    total = sum(pair["count"] for pair in pairs)
    disagreements = [pair for pair in pairs if pair["label_a"] != pair["label_b"]]
    matches = total - sum(pair["count"] for pair in disagreements)
    return Analytics(**counts, **audits, completed_pairs=total, agreements=matches,
                     agreement_rate=matches / total if total else None,
                     confused_pairs=disagreements[:10], reference_results=references)
