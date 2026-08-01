from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.api.deps import Db, storage_service
from atlas.core.errors import AtlasError
from atlas.models import Release, Site
from atlas.services.storage import StorageService

router = APIRouter(tags=["公开站点"])


def active_site(db: Session, slug: str) -> tuple[Site, Release]:
    site = db.scalar(
        select(Site).where(Site.slug == slug, Site.is_active.is_(True), Site.status != "deleted")
    )
    release = db.get(Release, site.active_release_id) if site and site.active_release_id else None
    if not site or not release:
        raise AtlasError(404, "site_not_found", "站点不存在")
    return site, release


@router.get("/api/runtime/{slug}.json")
def runtime(slug: str, db: Db) -> dict[str, object]:
    site, _ = active_site(db, slug)
    navigation = db.scalars(
        select(Site).where(Site.is_active.is_(True), Site.status != "deleted").order_by(Site.name)
    ).all()

    def payload(value: Site) -> dict[str, str]:
        return {
            "slug": value.slug,
            "name": value.name,
            "description": value.description,
            "url": f"/sites/{value.slug}/",
        }

    return {
        "site": payload(site),
        "platform": {"api_base": "/api", "sites_base": "/sites"},
        "navigation": [payload(item) for item in navigation],
        "links": [],
        "features": {"shared_navigation": True, "site_links": False},
    }


@router.get("/sites/{slug}", include_in_schema=False)
def redirect_site(slug: str) -> RedirectResponse:
    return RedirectResponse(f"/sites/{slug}/", status_code=308)


@router.get("/sites/{slug}/", include_in_schema=False)
@router.get("/sites/{slug}/{asset_path:path}", include_in_schema=False)
def serve_site(
    slug: str,
    db: Db,
    storage: StorageService = Depends(storage_service),
    asset_path: str = "",
) -> FileResponse:
    site, release = active_site(db, slug)
    file_path = storage.resolve_public_file(
        site.slug,
        release.rel_path,
        asset_path,
        site.entry_file,
        site.not_found_mode == "spa",
    )
    return FileResponse(file_path)
