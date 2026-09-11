from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import defer

from atlas.api.deps import CurrentUser, Db, audit_service, release_engine
from atlas.core.errors import AtlasError
from atlas.models import Release, Site
from atlas.repositories.sites import SiteRepository
from atlas.schemas import ReleaseRead, ReleaseSummary
from atlas.services.audit import AuditService
from atlas.services.release_engine import ReleaseEngine

router = APIRouter(tags=["版本"])


@router.get("/sites/{slug}/releases", response_model=list[ReleaseSummary])
def list_releases(slug: str, db: Db, user: CurrentUser) -> list[Release]:
    site = SiteRepository(db).by_slug(slug)
    if not site:
        raise AtlasError(404, "site_not_found", "站点不存在")
    return list(
        db.scalars(
            select(Release)
            .options(defer(Release.manifest_json))
            .where(Release.site_id == site.id)
            .order_by(Release.version.desc())
        )
    )


@router.post("/sites/{slug}/releases", response_model=ReleaseRead, status_code=201)
def publish_release(
    slug: str,
    request: Request,
    db: Db,
    user: CurrentUser,
    engine: Annotated[ReleaseEngine, Depends(release_engine)],
    audit: Annotated[AuditService, Depends(audit_service)],
    file: Annotated[UploadFile, File()],
    description: Annotated[str, Form()] = "",
) -> Release:
    site = SiteRepository(db).by_slug(slug)
    if not site:
        raise AtlasError(404, "site_not_found", "站点不存在")
    release = engine.publish(db, site, file, description, user.id)
    audit.record(
        db,
        request=request,
        actor=user,
        action="release.publish",
        resource_type="release",
        resource_id=release.id,
        details={"site": slug, "version": release.version},
    )
    return release


def _release_and_site(db: Db, release_id: int) -> tuple[Release, Site]:
    release = db.get(Release, release_id)
    site = db.get(Site, release.site_id) if release else None
    if not release or not site or site.status == "deleted":
        raise AtlasError(404, "release_not_found", "版本不存在")
    return release, site


@router.get("/releases/{release_id}", response_model=ReleaseRead)
def get_release(release_id: int, db: Db, user: CurrentUser) -> Release:
    return _release_and_site(db, release_id)[0]


@router.get("/releases/{release_id}/files")
def release_files(release_id: int, db: Db, user: CurrentUser) -> dict[str, object]:
    release, _ = _release_and_site(db, release_id)
    return {"release_id": release.id, "checksum": release.checksum, "files": release.manifest_json}


@router.post("/releases/{release_id}/activate", response_model=ReleaseRead)
def activate_release(
    release_id: int,
    request: Request,
    db: Db,
    user: CurrentUser,
    engine: Annotated[ReleaseEngine, Depends(release_engine)],
    audit: Annotated[AuditService, Depends(audit_service)],
) -> Release:
    release, site = _release_and_site(db, release_id)
    engine.activate(site, release)
    audit.record(
        db,
        request=request,
        actor=user,
        action="release.activate",
        resource_type="release",
        resource_id=release.id,
        details={"site": site.slug, "version": release.version},
    )
    return release


@router.delete("/releases/{release_id}", status_code=204)
def delete_release(
    release_id: int,
    request: Request,
    db: Db,
    user: CurrentUser,
    engine: Annotated[ReleaseEngine, Depends(release_engine)],
    audit: Annotated[AuditService, Depends(audit_service)],
) -> None:
    release, site = _release_and_site(db, release_id)
    engine.delete(db, site, release)
    audit.record(
        db,
        request=request,
        actor=user,
        action="release.delete",
        resource_type="release",
        resource_id=release_id,
        details={"site": site.slug, "version": release.version},
    )
