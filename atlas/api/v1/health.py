from pathlib import Path

from fastapi import APIRouter, Request
from sqlalchemy import text

from atlas.api.deps import Db
from atlas.core.config import Settings

router = APIRouter(prefix="/health", tags=["健康检查"])


@router.get("/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def ready(request: Request, db: Db) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    settings: Settings = request.app.state.settings
    if not Path(settings.storage_dir).is_dir():
        return {"status": "degraded"}
    return {"status": "ok"}
