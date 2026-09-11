from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select

from atlas.api.public import router as public_router
from atlas.api.v1 import router as v1_router
from atlas.core.config import Settings, get_settings
from atlas.core.errors import install_error_handlers
from atlas.core.logging import configure_logging
from atlas.core.security import ARGON2ID, PasswordService
from atlas.db.migrate import upgrade_database
from atlas.db.session import create_database_engine, create_session_factory
from atlas.middleware.host_filter import HostFilterMiddleware
from atlas.middleware.request_context import RequestContextMiddleware
from atlas.middleware.security import SecurityHeadersMiddleware
from atlas.migration import migrate_legacy
from atlas.models import User
from atlas.services.audit import AuditService
from atlas.services.auth import AuthService
from atlas.services.rate_limit import RateLimitService
from atlas.services.recycle import RecycleService
from atlas.services.release_engine import ReleaseEngine
from atlas.services.storage import StorageService

logger = logging.getLogger("atlas")


def _bootstrap(app: FastAPI) -> None:
    settings: Settings = app.state.settings
    if not settings.bootstrap_username or not settings.bootstrap_password:
        return
    with app.state.session_factory.begin() as db:
        if int(db.scalar(select(func.count()).select_from(User)) or 0):
            return
        password_hash = app.state.auth_service.passwords.hash(settings.bootstrap_password)
        db.add(
            User(
                username=settings.bootstrap_username,
                display_name=settings.bootstrap_username,
                password_hash=password_hash,
                password_algo=ARGON2ID,
                role="admin",
            )
        )


def _cleanup(app: FastAPI) -> None:
    with app.state.session_factory.begin() as db:
        purged = app.state.recycle_service.purge_expired(db)
        app.state.auth_service.cleanup_expired(db)
    if purged:
        logger.info("已清理 %s 个到期回收项", purged)


async def _cleanup_loop(app: FastAPI) -> None:
    while True:
        try:
            cleanup = asyncio.create_task(asyncio.to_thread(_cleanup, app))
            try:
                await asyncio.shield(cleanup)
            except asyncio.CancelledError:
                # 等待清理线程结束，避免数据库仍在使用时关闭 engine。
                await cleanup
                raise
        except Exception:
            logger.exception("后台清理任务失败")
        await asyncio.sleep(3600)


def create_app(config: Settings | None = None) -> FastAPI:
    settings = config or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        settings.ensure_directories()
        legacy_database = settings.data_dir / "app.db"
        if (
            settings.auto_migrate
            and not settings.database_path.exists()
            and legacy_database.is_file()
        ):
            try:
                migrate_legacy(settings, settings.data_dir)
            except Exception:
                for suffix in ("", "-wal", "-shm"):
                    Path(f"{settings.database_path}{suffix}").unlink(missing_ok=True)
                raise
        else:
            upgrade_database(settings.database_path)
        engine = create_database_engine(settings)
        app.state.session_factory = create_session_factory(engine)
        app.state.storage_service = StorageService(settings)
        app.state.auth_service = AuthService(PasswordService(), settings.session_hours)
        app.state.audit_service = AuditService()
        app.state.rate_limit_service = RateLimitService(settings.login_rate_limit)
        app.state.release_engine = ReleaseEngine(settings, app.state.storage_service)
        app.state.recycle_service = RecycleService(settings, app.state.storage_service)
        _bootstrap(app)
        task = asyncio.create_task(_cleanup_loop(app))
        logger.info("Atlas v2 已启动，数据目录：%s", settings.data_dir)
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            engine.dispose()

    app = FastAPI(title="Atlas", version="2.0.0", lifespan=lifespan)
    app.state.settings = settings
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(HostFilterMiddleware, settings=settings)
    app.add_middleware(RequestContextMiddleware)
    install_error_handlers(app)
    app.include_router(v1_router)
    app.include_router(public_router)

    web_dist = Path(__file__).resolve().parents[1] / "web" / "dist"
    assets = web_dist / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="web-assets")

    @app.get("/admin", include_in_schema=False)
    def old_admin_redirect() -> RedirectResponse:
        return RedirectResponse("/", status_code=308)

    @app.get("/{frontend_path:path}", include_in_schema=False)
    def frontend(frontend_path: str) -> Response:
        index = web_dist / "index.html"
        if index.is_file():
            return FileResponse(index)
        return JSONResponse(
            {"name": "Atlas", "version": "2.0.0", "message": "请先构建 web/ 管理台"}
        )

    return app


app = create_app()
