"""Credentials for local IPC and operator approval."""
import hashlib
import hmac
import os
import re
import stat
import time
from secrets import token_urlsafe

from services.api.store import connection


class AuthorizationError(Exception):
    pass


def read_token(variable):
    try:
        fd = os.open(os.environ[variable], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as handle:
            info = os.fstat(handle.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise ValueError
            token = handle.read(129).decode("ascii").strip()
            if re.fullmatch(r"[A-Za-z0-9_-]{32,128}", token):
                return token
    except (OSError, ValueError, KeyError):
        pass
    raise AuthorizationError("authorization-unavailable")


def authenticate(variable, supplied):
    expected = read_token(variable)
    if not isinstance(supplied, str) or not supplied.isascii() or not hmac.compare_digest(expected, supplied):
        raise AuthorizationError("authentication-required")
    return expected


def request_digest(data):
    return hashlib.sha256(data.model_dump_json(exclude={"approval_id"}).encode()).hexdigest()


def issue(data):
    if data.mode not in {"openrouter", "openrouter-local"} or data.paid_approved is not True or data.approval_id is not None:
        raise AuthorizationError("invalid-approval-request")
    identifier = token_urlsafe(32)
    now = time.time()
    with connection() as db:
        db.execute("DELETE FROM operator_approvals WHERE expires <= ?", (now,))
        if db.execute("SELECT COUNT(*) FROM operator_approvals").fetchone()[0] >= 100:
            raise AuthorizationError("too-many-approvals")
        db.execute("INSERT INTO operator_approvals VALUES (?, ?, ?)", (
            hashlib.sha256(identifier.encode()).hexdigest(), request_digest(data), now + 90,
        ))
    return identifier


def consume(db, data):
    if not data.approval_id:
        raise AuthorizationError("operator-approval-required")
    digest = hashlib.sha256(data.approval_id.encode()).hexdigest()
    row = db.execute(
        "DELETE FROM operator_approvals WHERE id = ? AND request_hash = ? AND expires > ? RETURNING expires",
        (digest, request_digest(data), time.time()),
    ).fetchone()
    if row is None:
        raise AuthorizationError("operator-approval-invalid")
    return row["expires"]


def autonomous_scope():
    return hashlib.sha256(read_token("BTP_AUTONOMOUS_SCOPE_FILE").encode()).hexdigest()


def require_autonomous_scope(approval):
    pinned = approval.get("autonomous_scope")
    if pinned is None:
        return
    try:
        active = autonomous_scope()
    except AuthorizationError:
        active = ""
    if not hmac.compare_digest(active, pinned):
        raise AuthorizationError("autonomous-authorization-revoked")
