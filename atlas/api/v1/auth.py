from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select

from atlas.api.deps import (
    SESSION_COOKIE,
    Db,
    auth_service,
    current_principal,
    rate_limit_service,
    settings,
)
from atlas.core.config import Settings
from atlas.core.errors import AtlasError
from atlas.models import Session, User
from atlas.schemas import LoginRequest, SessionRead, UserRead
from atlas.services.auth import AuthService
from atlas.services.rate_limit import RateLimitService

router = APIRouter(prefix="/auth", tags=["认证"])


@router.post("/login", response_model=UserRead)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Db,
    auth: Annotated[AuthService, Depends(auth_service)],
    limiter: Annotated[RateLimitService, Depends(rate_limit_service)],
    config: Annotated[Settings, Depends(settings)],
) -> User:
    ip = request.client.host if request.client else "unknown"
    key = f"{ip}:{payload.username.lower()}"
    limited, _ = limiter.status(db, key)
    if limited:
        response.headers["Retry-After"] = "60"
        raise AtlasError(429, "rate_limited", "登录尝试过多，请一分钟后重试")
    user = auth.authenticate(db, payload.username.strip(), payload.password)
    if not user:
        limiter.register_failure(db, key)
        db.flush()
        limited, remaining = limiter.status(db, key)
        db.commit()
        if limited:
            response.headers["Retry-After"] = "60"
        raise AtlasError(
            429 if limited else 401,
            "rate_limited" if limited else "invalid_credentials",
            (
                "登录尝试过多，请一分钟后重试"
                if limited
                else f"用户名或密码错误，还可尝试 {remaining} 次"
            ),
        )
    limiter.clear(db, key)
    plain, _ = auth.create_session(
        db,
        user,
        request.headers.get("user-agent"),
        request.client.host if request.client else None,
    )
    response.set_cookie(
        SESSION_COOKIE,
        plain,
        httponly=True,
        secure=config.force_secure_cookies,
        samesite="lax",
        max_age=config.session_hours * 3600,
        path="/",
    )
    return user


@router.post("/logout", status_code=204)
def logout(
    response: Response,
    db: Db,
    principal: Annotated[tuple[User, Session], Depends(current_principal)],
) -> None:
    principal[1].revoked_at = principal[1].last_seen_at
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me", response_model=UserRead)
def me(principal: Annotated[tuple[User, Session], Depends(current_principal)]) -> User:
    return principal[0]


@router.get("/sessions", response_model=list[SessionRead])
def sessions(
    db: Db, principal: Annotated[tuple[User, Session], Depends(current_principal)]
) -> list[Session]:
    return list(
        db.scalars(
            select(Session)
            .where(Session.user_id == principal[0].id, Session.revoked_at.is_(None))
            .order_by(Session.last_seen_at.desc())
        )
    )


@router.delete("/sessions")
def logout_all(
    response: Response,
    db: Db,
    principal: Annotated[tuple[User, Session], Depends(current_principal)],
    auth: Annotated[AuthService, Depends(auth_service)],
) -> dict[str, int]:
    count = auth.revoke_all(db, principal[0].id)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"revoked": count}
