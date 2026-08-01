from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select

from atlas.api.deps import Db, audit_service, auth_service
from atlas.core.errors import AtlasError
from atlas.core.security import ARGON2ID, PasswordPolicyError
from atlas.models import User
from atlas.schemas import SetupRequest, UserRead
from atlas.services.audit import AuditService
from atlas.services.auth import AuthService

router = APIRouter(prefix="/setup", tags=["初始化"])


@router.get("/status")
def setup_status(db: Db) -> dict[str, bool]:
    count = int(db.scalar(select(func.count()).select_from(User)) or 0)
    return {"required": count == 0}


@router.post("", response_model=UserRead, status_code=201)
def setup(
    payload: SetupRequest,
    request: Request,
    db: Db,
    auth: Annotated[AuthService, Depends(auth_service)],
    audit: Annotated[AuditService, Depends(audit_service)],
) -> User:
    if int(db.scalar(select(func.count()).select_from(User)) or 0):
        raise AtlasError(409, "already_initialized", "系统已经完成初始化")
    try:
        password_hash = auth.passwords.hash(payload.password)
    except PasswordPolicyError as exc:
        raise AtlasError(422, "weak_password", str(exc)) from exc
    user = User(
        username=payload.username.strip(),
        display_name=payload.display_name.strip(),
        password_hash=password_hash,
        password_algo=ARGON2ID,
        role="admin",
    )
    db.add(user)
    db.flush()
    audit.record(
        db,
        request=request,
        actor=user,
        action="setup.complete",
        resource_type="user",
        resource_id=user.id,
    )
    return user
