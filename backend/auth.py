import os
import time
from threading import Lock
from datetime import datetime, timedelta, timezone
from typing import Annotated

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError

from .crypto import OPENED, USE_CBC, encryption_key
from .db import DB, execute, rows
from .schemas import Token, User

router = APIRouter(prefix="/auth", tags=["Authentication"])
oauth = OAuth2PasswordBearer(tokenUrl="/api/auth/token")
passwords = PasswordHash.recommended()
dummy_hash = passwords.hash(os.urandom(32))


MAX_ATTEMPTS, WINDOW_SECONDS = 5, 15 * 60
# Per process only. Run one API worker, or move this to shared storage.
attempts: dict[tuple[str, str], list[float]] = {}
attempts_lock = Lock()


def reserve_attempt(key):
    """Count the attempt before checking the password so parallel guesses cannot slip through."""
    now = time.monotonic()
    with attempts_lock:
        for other in [k for k, v in attempts.items() if now - v[-1] >= WINDOW_SECONDS]:
            del attempts[other]
        recent = [t for t in attempts.get(key, []) if now - t < WINDOW_SECONDS]
        if len(recent) >= MAX_ATTEMPTS:
            wait = int(WINDOW_SECONDS - (now - recent[0])) + 1
            raise HTTPException(429, "Too many sign-in attempts. Try again later.",
                                headers={"Retry-After": str(wait)})
        attempts[key] = recent + [now]


def unauthorized():
    return HTTPException(401, "Invalid credentials or expired token", headers={"WWW-Authenticate": "Bearer"})


def signing_key():
    key = os.environ.get("LF_JWT_SECRET", "")
    if len(key.encode()) < 32:
        raise HTTPException(503, "Configure a signing key of at least 32 bytes")
    return key


@router.post("/token")
def login(request: Request, form: Annotated[OAuth2PasswordRequestForm, Depends()], db: DB) -> Token:
    """Use your email as username. Tokens expire after one hour."""
    key = (request.client.host if request.client else "", form.username.strip().casefold())
    reserve_attempt(key)
    execute(db, USE_CBC)
    users = rows(db, f"SELECT user_id, {OPENED} AS password_hash, is_active FROM AppUser WHERE email=%s",
                 (encryption_key(), form.username.strip()))
    hashed = (users[0]["password_hash"] if users else None) or dummy_hash
    try:
        if isinstance(hashed, (bytes, bytearray)):
            hashed = hashed.decode()
        valid = passwords.verify(form.password, hashed)
    except (UnknownHashError, ValueError):
        valid = False
    if not valid or not users or not users[0]["is_active"]:
        raise unauthorized()
    with attempts_lock:
        attempts.pop(key, None)
    now = datetime.now(timezone.utc)
    claims = {"sub": str(users[0]["user_id"]), "iat": now, "exp": now + timedelta(hours=1)}
    return Token(access_token=jwt.encode(claims, signing_key(), algorithm="HS256"))


def current_user(token: Annotated[str, Depends(oauth)], db: DB) -> User:
    try:
        claims = jwt.decode(token, signing_key(), algorithms=["HS256"], options={"require": ["exp", "sub"]})
        user_id = int(claims["sub"])
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise unauthorized() from None
    users = rows(db, "SELECT user_id,email,is_admin,is_active FROM AppUser WHERE user_id=%s AND is_active=1",
                 (user_id,))
    if not users:
        raise unauthorized()
    return User(**users[0])


Actor = Annotated[User, Depends(current_user)]


@router.get("/me")
def profile(actor: Actor) -> User:
    return actor


def require_admin(actor: Actor):
    if not actor.is_admin:
        raise HTTPException(403, "Administrator required")
    return actor


Admin = Annotated[User, Depends(require_admin)]


def access(db, actor, *, project_id=None, dataset_id=None, roles=(), active=False):
    """Scope a request to a live membership. In a write transaction hold the grant through commit."""
    sql = """SELECT p.project_id, p.status, m.project_role
             FROM Project p JOIN ProjectMember m USING(project_id) JOIN AppUser u USING(user_id)"""
    if dataset_id is not None:
        sql += " JOIN Dataset d USING(project_id) WHERE d.dataset_id=%s"
        if active:
            sql += " AND d.status='ACTIVE'"
        key = dataset_id
    else:
        sql += " WHERE p.project_id=%s"
        key = project_id
    sql += " AND m.user_id=%s AND u.is_active=1"
    if db.in_transaction:
        sql += " FOR SHARE"
    grants = rows(db, sql, (key, actor.user_id))
    if not grants or (roles and grants[0]["project_role"] not in roles):
        raise HTTPException(403, "Project access denied")
    if active and grants[0]["status"] != "ACTIVE":
        raise HTTPException(409, "Project is archived")
    return grants[0]
