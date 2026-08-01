from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select

from atlas.api.deps import CurrentAdmin, CurrentUser, Db, audit_service, auth_service
from atlas.core.errors import AtlasError
from atlas.core.security import ARGON2ID, PasswordPolicyError
from atlas.models import User
from atlas.repositories.users import UserRepository
from atlas.schemas import PasswordUpdate, UserCreate, UserRead, UserUpdate
from atlas.services.audit import AuditService
from atlas.services.auth import AuthService

router = APIRouter(prefix="/users", tags=["用户"])


@router.get("", response_model=list[UserRead])
def list_users(db: Db, admin: CurrentAdmin) -> list[User]:
    return list(db.scalars(select(User).order_by(User.created_at.asc())))


@router.post("", response_model=UserRead, status_code=201)
def create_user(
    payload: UserCreate,
    request: Request,
    db: Db,
    admin: CurrentAdmin,
    auth: Annotated[AuthService, Depends(auth_service)],
    audit: Annotated[AuditService, Depends(audit_service)],
) -> User:
    repository = UserRepository(db)
    if repository.by_username(payload.username):
        raise AtlasError(409, "username_exists", "用户名已存在")
    try:
        password_hash = auth.passwords.hash(payload.password)
    except PasswordPolicyError as exc:
        raise AtlasError(422, "weak_password", str(exc)) from exc
    user = User(
        username=payload.username.strip(),
        display_name=payload.display_name.strip(),
        password_hash=password_hash,
        password_algo=ARGON2ID,
        role=payload.role,
    )
    db.add(user)
    db.flush()
    audit.record(
        db,
        request=request,
        actor=admin,
        action="user.create",
        resource_type="user",
        resource_id=user.id,
        details={"username": user.username, "role": user.role},
    )
    return user


def _ensure_not_last_admin(db: Db, user: User, update: UserUpdate | None = None) -> None:
    removes_admin = update is None or update.role == "editor" or update.is_active is False
    if (
        user.role == "admin"
        and user.is_active
        and removes_admin
        and UserRepository(db).active_admin_count() <= 1
    ):
        raise AtlasError(409, "last_admin", "不能删除、停用或降级最后一名管理员")


@router.patch("/{user_id}", response_model=UserRead)
def update_user(
    user_id: int,
    payload: UserUpdate,
    request: Request,
    db: Db,
    admin: CurrentUser,
    audit: Annotated[AuditService, Depends(audit_service)],
) -> User:
    user = db.get(User, user_id)
    if not user:
        raise AtlasError(404, "user_not_found", "用户不存在")
    if admin.role != "admin" and admin.id != user_id:
        raise AtlasError(403, "admin_required", "只能修改自己的个人资料")
    if admin.role != "admin" and set(payload.model_fields_set) - {"display_name"}:
        raise AtlasError(403, "admin_required", "角色与状态只能由管理员修改")
    _ensure_not_last_admin(db, user, payload)
    changes = payload.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(user, key, value)
    audit.record(
        db,
        request=request,
        actor=admin,
        action="user.update",
        resource_type="user",
        resource_id=user.id,
        details={"fields": sorted(changes)},
    )
    return user


@router.delete("/{user_id}", status_code=204)
def delete_user(
    user_id: int,
    request: Request,
    db: Db,
    admin: CurrentAdmin,
    audit: Annotated[AuditService, Depends(audit_service)],
) -> None:
    user = db.get(User, user_id)
    if not user:
        raise AtlasError(404, "user_not_found", "用户不存在")
    _ensure_not_last_admin(db, user)
    username = user.username
    db.delete(user)
    audit.record(
        db,
        request=request,
        actor=admin,
        action="user.delete",
        resource_type="user",
        resource_id=user_id,
        details={"username": username},
    )


@router.post("/{user_id}/password", status_code=204)
def change_password(
    user_id: int,
    payload: PasswordUpdate,
    request: Request,
    db: Db,
    admin: CurrentUser,
    auth: Annotated[AuthService, Depends(auth_service)],
    audit: Annotated[AuditService, Depends(audit_service)],
) -> None:
    user = db.get(User, user_id)
    if not user:
        raise AtlasError(404, "user_not_found", "用户不存在")
    if admin.role != "admin" and admin.id != user_id:
        raise AtlasError(403, "admin_required", "只能修改自己的密码")
    try:
        user.password_hash = auth.passwords.hash(payload.password)
    except PasswordPolicyError as exc:
        raise AtlasError(422, "weak_password", str(exc)) from exc
    user.password_algo = ARGON2ID
    auth.revoke_all(db, user.id)
    audit.record(
        db,
        request=request,
        actor=admin,
        action="user.password.change",
        resource_type="user",
        resource_id=user.id,
    )
