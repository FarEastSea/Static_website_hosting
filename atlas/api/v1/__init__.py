from fastapi import APIRouter

from atlas.api.v1 import audit, auth, health, overview, recycle, releases, setup, sites, users

router = APIRouter(prefix="/api/v1")
router.include_router(auth.router)
router.include_router(setup.router)
router.include_router(sites.router)
router.include_router(releases.router)
router.include_router(recycle.router)
router.include_router(users.router)
router.include_router(audit.router)
router.include_router(health.router)
router.include_router(overview.router)
