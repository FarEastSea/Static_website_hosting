"""Health check endpoints.

Provides liveness and readiness probes for monitoring and orchestration.
"""

import shutil
from pathlib import Path

from fastapi import APIRouter

from app import config
from app.database import db_session

router = APIRouter(prefix="/api/health", tags=["health"])


@router.get("/live")
def live() -> dict:
    """Liveness probe — always returns 200 if the process is running."""
    return {"status": "ok"}


@router.get("/ready")
def ready() -> dict:
    """Readiness probe — checks database, storage, and disk."""
    checks = {
        "database": _check_database(),
        "storage": _check_storage(),
        "disk": _check_disk(),
    }
    all_ok = all(c["ok"] for c in checks.values())
    return {
        "status": "ok" if all_ok else "degraded",
        "checks": checks,
    }


def _check_database() -> dict:
    try:
        with db_session() as db:
            db.execute("SELECT 1").fetchone()
        return {"ok": True}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _check_storage() -> dict:
    try:
        config.SITES_DIR.mkdir(parents=True, exist_ok=True)
        test_file = config.SITES_DIR / ".healthcheck"
        test_file.write_text("ok")
        test_file.unlink()
        return {"ok": True}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _check_disk() -> dict:
    try:
        usage = shutil.disk_usage(config.SITES_DIR)
        free_mb = usage.free // (1024 * 1024)
        return {
            "ok": free_mb > 50,
            "free_mb": free_mb,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
