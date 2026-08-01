from __future__ import annotations

from typing import Annotated, cast

from fastapi import Cookie, Depends, Request
from sqlalchemy.orm import Session

from atlas.core.config import Settings
from atlas.core.errors import AtlasError
from atlas.db.session import get_session
from atlas.models import Session as LoginSession
from atlas.models import User
from atlas.services.audit import AuditService
from atlas.services.auth import AuthService
from atlas.services.rate_limit import RateLimitService
from atlas.services.recycle import RecycleService
from atlas.services.release_engine import ReleaseEngine
from atlas.services.storage import StorageService

SESSION_COOKIE = "atlas_session"
Db = Annotated[Session, Depends(get_session)]


def settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def auth_service(request: Request) -> AuthService:
    return cast(AuthService, request.app.state.auth_service)


def audit_service(request: Request) -> AuditService:
    return cast(AuditService, request.app.state.audit_service)


def rate_limit_service(request: Request) -> RateLimitService:
    return cast(RateLimitService, request.app.state.rate_limit_service)


def storage_service(request: Request) -> StorageService:
    return cast(StorageService, request.app.state.storage_service)


def release_engine(request: Request) -> ReleaseEngine:
    return cast(ReleaseEngine, request.app.state.release_engine)


def recycle_service(request: Request) -> RecycleService:
    return cast(RecycleService, request.app.state.recycle_service)


def current_principal(
    db: Db,
    auth: Annotated[AuthService, Depends(auth_service)],
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> tuple[User, LoginSession]:
    principal = auth.resolve_session(db, token)
    if not principal:
        raise AtlasError(401, "authentication_required", "请先登录")
    return principal


def current_user(
    principal: Annotated[tuple[User, LoginSession], Depends(current_principal)],
) -> User:
    return principal[0]


def current_admin(user: Annotated[User, Depends(current_user)]) -> User:
    if user.role != "admin":
        raise AtlasError(403, "admin_required", "此操作需要管理员权限")
    return user


CurrentUser = Annotated[User, Depends(current_user)]
CurrentAdmin = Annotated[User, Depends(current_admin)]
