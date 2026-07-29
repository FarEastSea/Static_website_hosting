import base64
import binascii
import hashlib
import hmac
import os
import time
from typing import Any

from fastapi import Cookie, Depends, HTTPException, status

from app import config

SESSION_COOKIE = "ssm_session"
SESSION_TTL_SECONDS = 8 * 60 * 60


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    if salt is None:
        salt = base64.urlsafe_b64encode(os.urandom(16)).decode("ascii")
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return base64.urlsafe_b64encode(digest).decode("ascii"), salt


def verify_password(password: str, stored_hash: str, salt: str) -> bool:
    password_hash, _ = hash_password(password, salt)
    return hmac.compare_digest(password_hash, stored_hash)


def _sign(payload: str) -> str:
    return hmac.new(config.SESSION_SECRET.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()


def create_session_token(user_id: int, username: str) -> str:
    expires_at = int(time.time()) + SESSION_TTL_SECONDS
    payload = f"{user_id}:{username}:{expires_at}"
    token = f"{payload}:{_sign(payload)}"
    return base64.urlsafe_b64encode(token.encode("utf-8")).decode("ascii")


def parse_session_token(token: str | None) -> dict[str, Any] | None:
    if not token:
        return None
    try:
        raw = base64.urlsafe_b64decode(token.encode("ascii")).decode("utf-8")
        user_id, username, expires_at, signature = raw.rsplit(":", 3)
        parsed_user_id = int(user_id)
        parsed_expires_at = int(expires_at)
    except (binascii.Error, UnicodeError, ValueError):
        return None

    payload = f"{user_id}:{username}:{expires_at}"
    if not hmac.compare_digest(signature, _sign(payload)):
        return None
    if parsed_expires_at < int(time.time()):
        return None
    return {"id": parsed_user_id, "username": username, "expires_at": parsed_expires_at}


def require_admin(session: str | None = Cookie(default=None, alias=SESSION_COOKIE)) -> dict[str, Any]:
    user = parse_session_token(session)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")

    from app.database import db_session

    with db_session() as db:
        row = db.execute(
            "SELECT id, username, role, is_active FROM users WHERE id = ?",
            (user["id"],),
        ).fetchone()
    if row is None or not row["is_active"]:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    if row["role"] != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin role required")

    return {"id": row["id"], "username": row["username"], "role": row["role"], "expires_at": user["expires_at"]}


AdminUser = Depends(require_admin)
