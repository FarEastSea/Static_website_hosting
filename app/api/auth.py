from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel

from app import config
from app.auth import (
    SESSION_COOKIE,
    create_session_token,
    require_admin,
    verify_password,
)
from app.database import db_session
from app.services.audit import AuditEntry
from app.services.audit import log as audit_log
from app.services.rate_limiter import RateLimiter

router = APIRouter(prefix="/api/auth", tags=["auth"])

_login_limiter = RateLimiter()


class LoginRequest(BaseModel):
    username: str
    password: str


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response) -> dict:
    # Rate limit: keyed by IP:username
    client_ip = request.client.host if request.client else "unknown"
    limit_key = f"{client_ip}:{payload.username}"

    if not _login_limiter.is_allowed(limit_key, max_attempts=config.LOGIN_RATE_LIMIT):
        audit_log(
            AuditEntry(
                actor=payload.username,
                action="login.rate_limited",
                resource_type="auth",
                result="rate_limited",
                ip_address=client_ip,
            )
        )
        response.status_code = 429
        return {"detail": "Too many login attempts. Try again later."}

    with db_session() as db:
        user = db.execute("SELECT * FROM users WHERE username = ?", (payload.username,)).fetchone()

    if (
        user is None
        or not user["is_active"]
        or user["role"] != "admin"
        or not verify_password(payload.password, user["password_hash"], user["salt"])
    ):
        response.status_code = 401
        return {"detail": "Invalid username or password"}

    # Successful login — reset rate limit for this key
    _login_limiter.reset(limit_key)

    token = create_session_token(user["id"], user["username"])
    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,
        secure=config.SSM_FORCE_SECURE_COOKIES,
        samesite="lax",
        path="/api/",
        max_age=8 * 60 * 60,
    )

    audit_log(
        AuditEntry(
            actor=user["username"],
            action="login.success",
            resource_type="auth",
            result="ok",
            ip_address=client_ip,
        )
    )

    return {"username": user["username"]}


@router.post("/logout")
def logout(response: Response, user: dict = Depends(require_admin)) -> dict:
    response.delete_cookie(SESSION_COOKIE, path="/api/")
    audit_log(
        AuditEntry(
            actor=user["username"],
            action="logout",
            resource_type="auth",
            result="ok",
        )
    )
    return {"ok": True}


@router.get("/me")
def me(user: dict = Depends(require_admin)) -> dict:
    return {"username": user["username"], "role": user["role"]}
