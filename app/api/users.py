from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.auth import hash_password, require_admin
from app.database import db_session
from app.services.audit import AuditEntry, log as audit_log
from app.models import is_valid_slug

router = APIRouter(prefix="/api/users", tags=["users"])


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=6, max_length=128)
    role: str = "admin"
    is_active: bool = True


class UserUpdate(BaseModel):
    password: str | None = Field(default=None, min_length=6, max_length=128)
    role: str | None = None
    is_active: bool | None = None


def _user_payload(row) -> dict:
    return {
        "id": row["id"],
        "username": row["username"],
        "role": row["role"],
        "is_active": bool(row["is_active"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _validate_role(role: str) -> str:
    normalized = role.strip().lower()
    if normalized != "admin":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only admin role is supported for now")
    return normalized


def _active_admin_count(db) -> int:
    return db.execute("SELECT COUNT(*) FROM users WHERE role = 'admin' AND is_active = 1").fetchone()[0]


@router.get("")
def list_users(user: dict = Depends(require_admin)) -> list[dict]:
    with db_session() as db:
        rows = db.execute("SELECT * FROM users ORDER BY created_at DESC").fetchall()
    return [_user_payload(row) for row in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_user(payload: UserCreate, user: dict = Depends(require_admin)) -> dict:
    role = _validate_role(payload.role)
    password_hash, salt = hash_password(payload.password)
    try:
        with db_session() as db:
            row = db.execute(
                """
                INSERT INTO users (username, password_hash, salt, is_admin, role, is_active)
                VALUES (?, ?, ?, 1, ?, ?)
                RETURNING *
                """,
                (payload.username.strip(), password_hash, salt, role, 1 if payload.is_active else 0),
            ).fetchone()
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists") from exc

    audit_log(
        AuditEntry(
            actor=user["username"],
            action="user.create",
            resource_type="user",
            resource_id=str(row["id"]),
        )
    )

    return _user_payload(row)


@router.patch("/{user_id}")
def update_user(user_id: int, payload: UserUpdate, current_user: dict = Depends(require_admin)) -> dict:
    updates = []
    values: list = []

    if payload.password:
        password_hash, salt = hash_password(payload.password)
        updates.extend(["password_hash = ?", "salt = ?"])
        values.extend([password_hash, salt])
    if payload.role is not None:
        updates.append("role = ?")
        values.append(_validate_role(payload.role))
    if payload.is_active is not None:
        updates.append("is_active = ?")
        values.append(1 if payload.is_active else 0)

    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No changes provided")

    updates.append("updated_at = CURRENT_TIMESTAMP")
    values.append(user_id)

    with db_session() as db:
        existing = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if existing is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        if existing["role"] == "admin" and payload.is_active is False and _active_admin_count(db) <= 1:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot disable the last active admin")

        row = db.execute(
            f"UPDATE users SET {', '.join(updates)} WHERE id = ? RETURNING *",
            values,
        ).fetchone()

    changes = [k for k, v in [("password", bool(payload.password)), ("role", payload.role is not None), ("is_active", payload.is_active is not None)] if v]
    audit_log(
        AuditEntry(
            actor=current_user["username"],
            action="user.update",
            resource_type="user",
            resource_id=str(user_id),
            details=f"changed: {', '.join(changes)}",
        )
    )

    return _user_payload(row)


@router.delete("/{user_id}")
def delete_user(user_id: int, current_user: dict = Depends(require_admin)) -> dict:
    if user_id == current_user["id"]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot delete your own account")

    with db_session() as db:
        existing = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if existing is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        if existing["role"] == "admin" and existing["is_active"] and _active_admin_count(db) <= 1:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot delete the last active admin")
        db.execute("DELETE FROM users WHERE id = ?", (user_id,))

    audit_log(
        AuditEntry(
            actor=current_user["username"],
            action="user.delete",
            resource_type="user",
            resource_id=str(user_id),
        )
    )

    return {"ok": True}
