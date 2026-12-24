from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query

from .auth import Actor, Admin, access, passwords
from .crypto import SEALED, USE_CBC, encryption_key, sealed
from .db import DB, audited_transaction, contains, execute, one, ordering, rows, transaction
from .schemas import (
    AccountStatus, Dataset, DatasetInput, DatasetUpdate, Grant, Id, Label, LabelInput,
    LabelUpdate, LogEntry, Member, MyProject, NewUser, Order, Project, ProjectInput,
    ProjectUpdate, Query_, User,
)

router = APIRouter()
admin_routes = APIRouter(tags=["Administration"])
MANAGER = ("MANAGER",)
# Project and Dataset names use a binary collation, so search and sort override it.
CI = "COLLATE utf8mb4_0900_ai_ci"


@admin_routes.get("/users")
def users(db: DB, admin: Admin, q: Query_ | None = None,
          sort: Literal["user_id", "email", "is_active"] = "user_id", order: Order = "asc") -> list[User]:
    sql, args = "SELECT user_id,email,is_admin,is_active FROM AppUser", []
    if q:
        sql += " WHERE email LIKE %s"
        args.append(contains(q))
    columns = {"user_id": "user_id", "email": "email", "is_active": "is_active"}
    return rows(db, sql + ordering(columns, sort, order, "user_id"), tuple(args))


@admin_routes.post("/users", status_code=201)
def create_user(body: NewUser, db: DB, admin: Admin) -> User:
    digest = passwords.hash(body.password.get_secret_value())
    execute(db, USE_CBC)
    with audited_transaction(db, admin.user_id):
        user_id = execute(db, f"INSERT INTO AppUser(email,password_hash,password_iv) VALUES(%s,{SEALED})",
                          (body.email, *sealed(digest, encryption_key())))
    return User(user_id=user_id, email=body.email, is_admin=False, is_active=True)


def require_remaining_manager(db, project_id: int, excluded_user_id: int) -> None:
    """Lock project managers and ensure at least one other active manager remains."""
    managers = rows(
        db,
        """SELECT p.name, m.user_id, u.is_active
           FROM Project p
           JOIN ProjectMember m USING (project_id)
           JOIN AppUser u USING (user_id)
           WHERE p.project_id = %s AND m.project_role = 'MANAGER'
           ORDER BY m.user_id
           FOR UPDATE""",
        (project_id,),
    )
    if any(m["user_id"] == excluded_user_id for m in managers):
        if not any(m["user_id"] != excluded_user_id and m["is_active"] for m in managers):
            raise HTTPException(
                409,
                f"Assign another active manager to {managers[0]['name']} before changing this account.",
            )


@admin_routes.put("/users/{user_id}/status", status_code=204)
def change_account(user_id: Id, body: AccountStatus, db: DB, admin: Admin):
    if user_id == admin.user_id and not body.is_active:
        raise HTTPException(409, "Cannot deactivate your own account")
    with audited_transaction(db, admin.user_id):
        if not body.is_active:
            managed = rows(
                db,
                """SELECT project_id FROM ProjectMember
                   WHERE user_id=%s AND project_role='MANAGER'
                   ORDER BY project_id FOR SHARE""",
                (user_id,),
            )
            for item in managed:
                require_remaining_manager(db, item["project_id"], user_id)
        one(db, "SELECT user_id FROM AppUser WHERE user_id=%s FOR UPDATE", (user_id,))
        execute(db, "UPDATE AppUser SET is_active=%s WHERE user_id=%s", (body.is_active, user_id))


@admin_routes.get("/audit")
def audit(db: DB, admin: Admin, limit: Annotated[int, Query(ge=1, le=500)] = 100,
          before: Id | None = None) -> list[LogEntry]:
    return rows(db, """SELECT log_id,actor_id,action,entity_type,entity_key,detail,occurred_at
                       FROM AuditLog WHERE (%s IS NULL OR log_id < %s) ORDER BY log_id DESC LIMIT %s""",
                (before, before, limit))


@admin_routes.get("/admin/projects")
def all_projects(db: DB, admin: Admin, q: Query_ | None = None,
                 sort: Literal["project_id", "name", "status"] = "project_id",
                 order: Order = "asc") -> list[Project]:
    sql, args = "SELECT project_id,name,audit_rate,status FROM Project", []
    if q:
        sql += f" WHERE name {CI} LIKE %s"
        args.append(contains(q))
    columns = {"project_id": "project_id", "name": f"name {CI}", "status": "status"}
    return rows(db, sql + ordering(columns, sort, order, "project_id"), tuple(args))


@router.get("/projects")
def projects(db: DB, actor: Actor, q: Query_ | None = None,
             sort: Literal["project_id", "name", "status"] = "project_id",
             order: Order = "asc") -> list[MyProject]:
    sql = """SELECT p.project_id,p.name,p.audit_rate,p.status,m.project_role
             FROM Project p JOIN ProjectMember m USING(project_id) WHERE m.user_id=%s"""
    args = [actor.user_id]
    if q:
        sql += f" AND p.name {CI} LIKE %s"
        args.append(contains(q))
    columns = {"project_id": "p.project_id", "name": f"p.name {CI}", "status": "p.status"}
    return rows(db, sql + ordering(columns, sort, order, "p.project_id"), tuple(args))


@router.post("/projects", status_code=201)
def create_project(body: ProjectInput, db: DB, actor: Actor) -> Project:
    """An administrator or existing manager can create a project and becomes its first manager."""
    with audited_transaction(db, actor.user_id):
        if not actor.is_admin and not rows(db, """SELECT project_id FROM ProjectMember
                WHERE user_id=%s AND project_role='MANAGER' LIMIT 1 FOR SHARE""", (actor.user_id,)):
            raise HTTPException(403, "Manager or administrator required")
        project_id = execute(db, "INSERT INTO Project(name,audit_rate,status) VALUES(%s,%s,%s)",
                             (body.name, body.audit_rate, body.status))
        execute(db, "INSERT INTO ProjectMember(project_id,user_id,project_role) VALUES(%s,%s,'MANAGER')",
                (project_id, actor.user_id))
    return Project(project_id=project_id, **body.model_dump())


@router.get("/projects/{project_id}")
def project(project_id: Id, db: DB, actor: Actor) -> Project:
    access(db, actor, project_id=project_id)
    return one(db, "SELECT project_id,name,audit_rate,status FROM Project WHERE project_id=%s", (project_id,))


@router.put("/projects/{project_id}")
def update_project(project_id: Id, body: ProjectUpdate, db: DB, actor: Actor) -> Project:
    with transaction(db):
        access(db, actor, project_id=project_id, roles=MANAGER)
        execute(db, "UPDATE Project SET name=%s,audit_rate=%s,status=%s WHERE project_id=%s",
                (body.name, body.audit_rate, body.status, project_id))
    return Project(project_id=project_id, **body.model_dump())


@router.delete("/projects/{project_id}", status_code=204)
def delete_project(project_id: Id, db: DB, actor: Actor):
    """Only an empty project with a single manager can be removed."""
    with audited_transaction(db, actor.user_id):
        access(db, actor, project_id=project_id, roles=MANAGER)
        execute(db, "DELETE FROM ProjectMember WHERE project_id=%s AND user_id=%s", (project_id, actor.user_id))
        execute(db, "DELETE FROM Project WHERE project_id=%s", (project_id,))


@router.get("/projects/{project_id}/members")
def members(project_id: Id, db: DB, actor: Actor) -> list[Member]:
    if not actor.is_admin:
        access(db, actor, project_id=project_id, roles=MANAGER)
    return rows(db, """SELECT user_id,email,project_role,is_active FROM ProjectMember JOIN AppUser USING(user_id)
                       WHERE project_id=%s ORDER BY user_id""", (project_id,))


@router.put("/projects/{project_id}/members/{user_id}", status_code=204)
def grant(project_id: Id, user_id: Id, body: Grant, db: DB, admin: Admin):
    with audited_transaction(db, admin.user_id):
        if body.project_role != "MANAGER":
            require_remaining_manager(db, project_id, user_id)
        else:
            rows(db, "SELECT user_id FROM AppUser WHERE user_id=%s FOR SHARE", (user_id,))
        execute(db, """INSERT INTO ProjectMember(project_id,user_id,project_role) VALUES(%s,%s,%s)
                       ON DUPLICATE KEY UPDATE project_role=%s""",
                (project_id, user_id, body.project_role, body.project_role))


@router.delete("/projects/{project_id}/members/{user_id}", status_code=204)
def revoke(project_id: Id, user_id: Id, db: DB, admin: Admin):
    with audited_transaction(db, admin.user_id):
        require_remaining_manager(db, project_id, user_id)
        execute(db, "DELETE FROM ProjectMember WHERE project_id=%s AND user_id=%s", (project_id, user_id))


@router.get("/projects/{project_id}/datasets")
def datasets(project_id: Id, db: DB, actor: Actor, q: Query_ | None = None,
             sort: Literal["dataset_id", "name", "status"] = "dataset_id",
             order: Order = "asc") -> list[Dataset]:
    access(db, actor, project_id=project_id)
    sql, args = "SELECT dataset_id,project_id,name,status FROM Dataset WHERE project_id=%s", [project_id]
    if q:
        sql += f" AND name {CI} LIKE %s"
        args.append(contains(q))
    columns = {"dataset_id": "dataset_id", "name": f"name {CI}", "status": "status"}
    return rows(db, sql + ordering(columns, sort, order, "dataset_id"), tuple(args))


@router.post("/projects/{project_id}/datasets", status_code=201)
def create_dataset(project_id: Id, body: DatasetInput, db: DB, actor: Actor) -> Dataset:
    with transaction(db):
        access(db, actor, project_id=project_id, roles=MANAGER, active=True)
        dataset_id = execute(db, "INSERT INTO Dataset(project_id,name,status) VALUES(%s,%s,%s)",
                             (project_id, body.name, body.status))
    return Dataset(dataset_id=dataset_id, project_id=project_id, **body.model_dump())


@router.get("/datasets/{dataset_id}")
def dataset(dataset_id: Id, db: DB, actor: Actor) -> Dataset:
    access(db, actor, dataset_id=dataset_id)
    return one(db, "SELECT dataset_id,project_id,name,status FROM Dataset WHERE dataset_id=%s", (dataset_id,))


@router.put("/datasets/{dataset_id}")
def update_dataset(dataset_id: Id, body: DatasetUpdate, db: DB, actor: Actor) -> Dataset:
    with transaction(db):
        membership = access(db, actor, dataset_id=dataset_id, roles=MANAGER)
        execute(db, "UPDATE Dataset SET name=%s,status=%s WHERE dataset_id=%s",
                (body.name, body.status, dataset_id))
    return Dataset(dataset_id=dataset_id, project_id=membership["project_id"], **body.model_dump())


@router.delete("/datasets/{dataset_id}", status_code=204)
def delete_dataset(dataset_id: Id, db: DB, actor: Actor):
    with transaction(db):
        access(db, actor, dataset_id=dataset_id, roles=MANAGER)
        execute(db, "DELETE FROM Dataset WHERE dataset_id=%s", (dataset_id,))


@router.get("/projects/{project_id}/labels")
def labels(project_id: Id, db: DB, actor: Actor, q: Query_ | None = None,
           sort: Literal["label_id", "label_name", "is_active"] = "label_id",
           order: Order = "asc") -> list[Label]:
    access(db, actor, project_id=project_id)
    sql, args = "SELECT project_id,label_id,label_name,is_active FROM Label WHERE project_id=%s", [project_id]
    if q:
        sql += f" AND label_name {CI} LIKE %s"
        args.append(contains(q))
    columns = {"label_id": "label_id", "label_name": "label_name", "is_active": "is_active"}
    return rows(db, sql + ordering(columns, sort, order, "label_id"), tuple(args))


@router.post("/projects/{project_id}/labels", status_code=201)
def create_label(project_id: Id, body: LabelInput, db: DB, actor: Actor) -> Label:
    with transaction(db):
        access(db, actor, project_id=project_id, roles=MANAGER, active=True)
        label_id = execute(db, "INSERT INTO Label(project_id,label_name,is_active) VALUES(%s,%s,%s)",
                           (project_id, body.label_name, body.is_active))
    return Label(project_id=project_id, label_id=label_id, **body.model_dump())


@router.put("/projects/{project_id}/labels/{label_id}")
def update_label(project_id: Id, label_id: Id, body: LabelUpdate, db: DB, actor: Actor) -> Label:
    with transaction(db):
        access(db, actor, project_id=project_id, roles=MANAGER, active=True)
        one(db, "SELECT label_id FROM Label WHERE project_id=%s AND label_id=%s FOR UPDATE", (project_id, label_id))
        execute(db, "UPDATE Label SET label_name=%s,is_active=%s WHERE project_id=%s AND label_id=%s",
                (body.label_name, body.is_active, project_id, label_id))
    return Label(project_id=project_id, label_id=label_id, **body.model_dump())


@router.delete("/projects/{project_id}/labels/{label_id}", status_code=204)
def delete_label(project_id: Id, label_id: Id, db: DB, actor: Actor):
    with transaction(db):
        access(db, actor, project_id=project_id, roles=MANAGER)
        one(db, "SELECT label_id FROM Label WHERE project_id=%s AND label_id=%s FOR UPDATE", (project_id, label_id))
        execute(db, "DELETE FROM Label WHERE project_id=%s AND label_id=%s", (project_id, label_id))
