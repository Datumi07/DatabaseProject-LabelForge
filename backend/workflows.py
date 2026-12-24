import os
from hashlib import sha256
from io import BytesIO
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Response, UploadFile
from PIL import Image

from .auth import Actor, access
from .db import DB, ROOT, contains, execute, image_number, one, ordering, rows, transaction, workflow
from .schemas import (
    Annotation, Assignment, Decision, Id, ImageKey, ImageState, Number, Order, Pair, Query_,
    Reason, Reference, ReferenceRecord, Replacement, Review, Task, WorkflowStatus,
)

router = APIRouter(prefix="/datasets/{dataset_id}", tags=["Images and workflow"])
IMAGE = "/images/{image_no}"
IMAGE_ROOT = (ROOT / os.getenv("LF_IMAGE_ROOT", "data/build")).resolve()
MAX_UPLOAD = 10 * 1024 * 1024


@router.post("/images", status_code=201)
def upload_image(dataset_id: Id, file: UploadFile, db: DB, actor: Actor) -> ImageKey:
    """Register a PNG up to 10 MiB. MySQL allocates the dataset-local image number."""
    access(db, actor, dataset_id=dataset_id, roles=("MANAGER",), active=True)
    data = file.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "PNG exceeds 10 MiB")
    try:
        with Image.open(BytesIO(data), formats=["PNG"]) as image:
            image.verify()
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise HTTPException(422, "Expected a valid PNG") from None
    relative = f"images/{uuid4().hex}.png"
    path = IMAGE_ROOT / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as output:
            output.write(data)
        with transaction(db):
            access(db, actor, dataset_id=dataset_id, roles=("MANAGER",), active=True)
            execute(db, "INSERT INTO Image(dataset_id,file_path,file_sha256) VALUES(%s,%s,%s)",
                    (dataset_id, relative, sha256(data).digest()))
            owner = one(db, "SELECT last_image_no FROM Dataset WHERE dataset_id=%s FOR UPDATE", (dataset_id,))
    except FileExistsError:
        raise HTTPException(409, "Upload path already exists") from None
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return ImageKey(dataset_id=dataset_id, image_no=owner["last_image_no"])


@router.get("/images")
def images(dataset_id: Id, db: DB, actor: Actor, status: WorkflowStatus | None = None,
           annotator_id: Id | None = None, q: Query_ | None = None,
           sort: Literal["image_no", "workflow_status"] = "image_no",
           order: Order = "asc") -> list[ImageState]:
    access(db, actor, dataset_id=dataset_id, roles=("MANAGER", "REVIEWER"))
    sql = """SELECT i.dataset_id,i.image_no,w.workflow_status,
                              NULLIF(i.last_revision_no,0) AS revision_no,
                              r.label_id AS approved_label_id
                       FROM ImageWorkflow w JOIN Image i USING(dataset_id,image_no)
                       LEFT JOIN LabelRevision r ON r.dataset_id=i.dataset_id
                            AND r.image_no=i.image_no AND r.revision_no=i.last_revision_no
                       WHERE i.dataset_id=%s AND (%s IS NULL OR w.workflow_status=%s)
                       AND (%s IS NULL OR EXISTS (SELECT 1 FROM Assignment a WHERE a.dataset_id=i.dataset_id
                            AND a.image_no=i.image_no AND a.live_marker=1 AND a.annotator_id=%s))"""
    args = [dataset_id, status, status, annotator_id, annotator_id]
    if q:
        sql += " AND CAST(i.image_no AS CHAR) LIKE %s"
        args.append(image_number(q))
    columns = {"image_no": "i.image_no", "workflow_status": "w.workflow_status"}
    return rows(db, sql + ordering(columns, sort, order, "i.image_no"), tuple(args))


@router.get(IMAGE + "/content", response_class=Response,
            responses={200: {"content": {"image/png": {"schema": {"type": "string", "format": "binary"}}}}})
def image_content(dataset_id: Id, image_no: Number, db: DB, actor: Actor):
    membership = access(db, actor, dataset_id=dataset_id)
    if membership["project_role"] == "ANNOTATOR":
        one(db, """SELECT assignment_id FROM Assignment WHERE dataset_id=%s AND image_no=%s
                   AND annotator_id=%s AND live_marker=1""", (dataset_id, image_no, actor.user_id))
    image = one(db, "SELECT file_path,file_sha256 FROM Image WHERE dataset_id=%s AND image_no=%s",
                (dataset_id, image_no))
    path = (IMAGE_ROOT / image["file_path"]).resolve()
    if not path.is_relative_to(IMAGE_ROOT / "images") or path.suffix.lower() != ".png" or not path.is_file():
        raise HTTPException(404, "Image unavailable")
    data = path.read_bytes()
    if sha256(data).digest() != image["file_sha256"]:
        raise HTTPException(409, "Image checksum mismatch")
    return Response(data, media_type="image/png", headers={"Cache-Control": "private, no-store"})


@router.get("/references")
def references(dataset_id: Id, db: DB, actor: Actor) -> list[ReferenceRecord]:
    """Manager-only list of hidden reference images and verified answers."""
    access(db, actor, dataset_id=dataset_id, roles=("MANAGER",))
    return rows(db, """SELECT dataset_id,image_no,verified_label_id FROM ReferenceItem
                       WHERE dataset_id=%s ORDER BY image_no""", (dataset_id,))


@router.post(IMAGE + "/reference", status_code=204)
def register_reference(dataset_id: Id, image_no: Number, body: Reference, db: DB, actor: Actor):
    """Register a hidden answer before any assignments exist."""
    with transaction(db):
        access(db, actor, dataset_id=dataset_id, roles=("MANAGER",), active=True)
        one(db, "SELECT image_no FROM Image WHERE dataset_id=%s AND image_no=%s FOR SHARE",
            (dataset_id, image_no))
        execute(db, "INSERT INTO ReferenceItem(dataset_id,image_no,verified_label_id) VALUES(%s,%s,%s)",
                (dataset_id, image_no, body.verified_label_id))


@router.get("/assignments")
def assignments(dataset_id: Id, db: DB, actor: Actor, image_no: Number | None = None,
                annotator_id: Id | None = None) -> list[Assignment]:
    """Manager history including cancelled attempts."""
    access(db, actor, dataset_id=dataset_id, roles=("MANAGER",))
    return rows(db, """SELECT a.assignment_id,a.dataset_id,a.image_no,a.annotator_id,a.slot_no,
                              a.assigned_at,a.cancelled_at,a.cancel_reason,n.label_id,n.submitted_at
                       FROM Assignment a LEFT JOIN Annotation n USING(assignment_id)
                       WHERE a.dataset_id=%s AND (%s IS NULL OR a.image_no=%s)
                         AND (%s IS NULL OR a.annotator_id=%s) ORDER BY a.assignment_id""",
                (dataset_id, image_no, image_no, annotator_id, annotator_id))


@router.post(IMAGE + "/assignments", status_code=204)
def assign_pair(dataset_id: Id, image_no: Number, body: Pair, actor: Actor):
    workflow("sp_assign_pair", dataset_id, image_no, actor.user_id, body.first_annotator, body.second_annotator)


@router.post(IMAGE + "/assignments/{assignment_id}/cancel", status_code=204)
def cancel_assignment(dataset_id: Id, image_no: Number, assignment_id: Id, body: Reason, actor: Actor):
    workflow("sp_cancel_assignment", dataset_id, image_no, actor.user_id, assignment_id, body.reason)


@router.post(IMAGE + "/reassign", status_code=204)
def reassign(dataset_id: Id, image_no: Number, body: Replacement, actor: Actor):
    workflow("sp_reassign", dataset_id, image_no, actor.user_id,
             body.slot_no, body.replacement_annotator, body.reason)


@router.get("/tasks")
def my_tasks(dataset_id: Id, db: DB, actor: Actor) -> list[Task]:
    """Only my live assignments and my own submissions. No peer or reference answers."""
    access(db, actor, dataset_id=dataset_id, roles=("ANNOTATOR",), active=True)
    return rows(db, """SELECT a.dataset_id,a.image_no,a.assignment_id,n.label_id,n.submitted_at
                       FROM Assignment a LEFT JOIN Annotation n USING(assignment_id)
                       WHERE a.dataset_id=%s AND a.annotator_id=%s AND a.live_marker=1 ORDER BY a.image_no""",
                (dataset_id, actor.user_id))


@router.post(IMAGE + "/annotations", status_code=204)
def submit_annotation(dataset_id: Id, image_no: Number, body: Annotation, actor: Actor):
    """Submit once. On a network timeout check GET tasks before retrying."""
    workflow("sp_submit_annotation", dataset_id, image_no, actor.user_id, body.assignment_id, body.label_id)


@router.get("/reviews")
def reviews(dataset_id: Id, db: DB, actor: Actor, open_only: bool = True,
            image_no: Number | None = None, q: Query_ | None = None,
            sort: Literal["opened_at", "image_no", "case_type"] = "opened_at",
            order: Order = "asc") -> list[Review]:
    membership = access(db, actor, dataset_id=dataset_id, roles=("REVIEWER", "MANAGER"))
    sql = """
        SELECT c.dataset_id,c.image_no,c.case_no,c.case_type,c.opened_at,c.resolved_at,
               c.reviewer_id,c.decision_reason,n1.label_id AS first_label_id,n2.label_id AS second_label_id,
               prior.label_id AS previous_label_id,decision.label_id AS approved_label_id
        FROM ReviewCase c
        JOIN Assignment a1 ON a1.dataset_id=c.dataset_id AND a1.image_no=c.image_no
            AND a1.slot_no=1 AND a1.live_marker=1
        JOIN Assignment a2 ON a2.dataset_id=c.dataset_id AND a2.image_no=c.image_no
            AND a2.slot_no=2 AND a2.live_marker=1
        JOIN Annotation n1 ON n1.assignment_id=a1.assignment_id
        JOIN Annotation n2 ON n2.assignment_id=a2.assignment_id
        JOIN Image i ON i.dataset_id=c.dataset_id AND i.image_no=c.image_no
        LEFT JOIN LabelRevision decision ON decision.dataset_id=c.dataset_id
            AND decision.image_no=c.image_no AND decision.case_no=c.case_no
        LEFT JOIN LabelRevision prior ON prior.dataset_id=c.dataset_id AND prior.image_no=c.image_no
            AND prior.revision_no=COALESCE(decision.revision_no-1,i.last_revision_no)
        WHERE c.dataset_id=%s AND (NOT %s OR c.open_marker=1)
          AND (%s IS NULL OR c.image_no=%s) AND (%s OR (a1.annotator_id<>%s AND a2.annotator_id<>%s))"""
    args = [dataset_id, open_only, image_no, image_no,
            membership["project_role"] == "MANAGER", actor.user_id, actor.user_id]
    if q:
        sql += """ AND (CAST(c.image_no AS CHAR) LIKE %s
                        OR c.case_type COLLATE utf8mb4_0900_ai_ci LIKE %s
                        OR c.decision_reason COLLATE utf8mb4_0900_ai_ci LIKE %s)"""
        args += [image_number(q), contains(q), contains(q)]
    columns = {"opened_at": "c.opened_at", "image_no": "c.image_no", "case_type": "c.case_type"}
    return rows(db, sql + ordering(columns, sort, order, "c.image_no", "c.case_no"), tuple(args))


@router.post(IMAGE + "/reviews/{case_no}/resolve", status_code=204)
def resolve_review(dataset_id: Id, image_no: Number, case_no: Number, body: Decision, actor: Actor):
    workflow("sp_resolve_review", dataset_id, image_no, actor.user_id, case_no, body.label_id, body.reason)


@router.post(IMAGE + "/corrections", status_code=204)
def reopen_review(dataset_id: Id, image_no: Number, body: Reason, db: DB, actor: Actor):
    """Reviewer only. Opens a correction case on an approved image they did not annotate."""
    with transaction(db):
        if rows(db, """SELECT 1 FROM Assignment a JOIN Annotation n USING(assignment_id)
                       WHERE a.dataset_id=%s AND a.image_no=%s AND a.annotator_id=%s FOR SHARE""",
                (dataset_id, image_no, actor.user_id)):
            raise HTTPException(403, "Annotators cannot review their own submissions")
    workflow("sp_reopen_review", dataset_id, image_no, actor.user_id, body.reason)
