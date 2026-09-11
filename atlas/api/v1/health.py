from pathlib import Path

from fastapi import APIRouter, Request, Response
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from atlas.api.deps import Db
from atlas.core.config import Settings

router = APIRouter(prefix="/health", tags=["健康检查"])


@router.get("/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def ready(request: Request, response: Response, db: Db) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        response.status_code = 503
        return {"status": "degraded"}
    settings: Settings = request.app.state.settings
    if not Path(settings.storage_dir).is_dir():
        response.status_code = 503
        return {"status": "degraded"}
    return {"status": "ok"}
