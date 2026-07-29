from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field

from app import config
from app.auth import SESSION_COOKIE, create_session_token, hash_password
from app.database import db_session

router = APIRouter(prefix="/api/setup", tags=["setup"])


class SetupRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=8, max_length=256)


def _is_pending() -> bool:
    with db_session() as db:
        return db.execute("SELECT 1 FROM users LIMIT 1").fetchone() is None


@router.get("/status")
def setup_status() -> dict:
    return {"required": _is_pending()}


@router.post("", status_code=status.HTTP_201_CREATED)
def setup(payload: SetupRequest, response: Response) -> dict:
    username = payload.username.strip()
    if len(username) < 3:
        raise HTTPException(status_code=422, detail="用户名至少需要 3 个字符")

    password_hash, salt = hash_password(payload.password)
    try:
        with db_session() as db:
            if db.execute("SELECT 1 FROM users LIMIT 1").fetchone():
                raise HTTPException(status_code=409, detail="系统已经完成初始化")
            cursor = db.execute(
                """INSERT INTO users (username, password_hash, salt, is_admin, role, is_active)
                   VALUES (?, ?, ?, 1, 'admin', 1)""",
                (username, password_hash, salt),
            )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=409, detail="初始化发生冲突，请刷新页面后重试") from exc

    token = create_session_token(cursor.lastrowid, username)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,
        secure=config.SSM_FORCE_SECURE_COOKIES,
        samesite="lax",
        path="/api/",
        max_age=8 * 60 * 60,
    )
    return {"username": username}
