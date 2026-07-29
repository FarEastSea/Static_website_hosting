import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app import config
from app.api import auth, health, releases, runtime, setup, sites, users
from app.database import init_db
from app.middleware.host_filter import HostFilterMiddleware
from app.middleware.logging_middleware import LoggingMiddleware
from app.middleware.security import SecurityHeadersMiddleware
from app.services.release_manager import ReleaseManager
from app.services.site_locker import SiteLocker
from app.services.site_registry import resolve_site_file
from app.services.site_storage import SiteStorage

logger = logging.getLogger("ssm")

# Global services
_locker = SiteLocker(config.LOCK_DIR)
_storage = SiteStorage(config.SITES_DIR, _locker)
_release_manager = ReleaseManager(config.SITES_DIR, _locker)


def get_storage() -> SiteStorage:
    return _storage


def get_release_manager() -> ReleaseManager:
    return _release_manager


def get_locker() -> SiteLocker:
    return _locker


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    config.ensure_directories()
    config.validate_production_config()
    init_db()
    # Wire up global services to API modules
    sites._init(_storage, _release_manager)
    releases.set_manager(_release_manager)
    logger.info(
        "Static Site Manager started (env=%s, admin_hosts=%s, sites_hosts=%s)",
        config.SSM_ENV,
        config.SSM_ADMIN_HOSTS or "(any)",
        config.SSM_SITES_HOSTS or "(none)",
    )
    yield
    logger.info("Static Site Manager stopped")


app = FastAPI(title="Static Site Manager", lifespan=lifespan)


# Middleware — order matters: logging first, host filter, then security
app.add_middleware(LoggingMiddleware)
app.add_middleware(HostFilterMiddleware)
app.add_middleware(SecurityHeadersMiddleware)

# API routers
app.include_router(auth.router)
app.include_router(setup.router)
app.include_router(sites.router)
app.include_router(users.router)
app.include_router(runtime.router)
app.include_router(health.router)
app.include_router(releases.router)
app.mount("/static", StaticFiles(directory=config.BASE_DIR / "static"), name="static")


@app.get("/")
def root() -> RedirectResponse:
    return RedirectResponse(url="/admin")


@app.get("/admin")
def admin_page() -> FileResponse:
    return FileResponse(config.BASE_DIR / "static" / "admin" / "index.html")


@app.get("/sites/{slug}")
def redirect_site_root(slug: str) -> RedirectResponse:
    return RedirectResponse(url=f"/sites/{slug}/")


@app.get("/sites/{slug}/")
def site_index(slug: str) -> FileResponse:
    return FileResponse(resolve_site_file(slug, release_manager=_release_manager))


@app.get("/sites/{slug}/{asset_path:path}")
def site_asset(slug: str, asset_path: str) -> FileResponse:
    return FileResponse(resolve_site_file(slug, asset_path, release_manager=_release_manager))
