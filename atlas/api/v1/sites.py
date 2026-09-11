from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.sql import ColumnElement, Subquery

from atlas.api.deps import CurrentUser, Db, audit_service, recycle_service
from atlas.core.errors import AtlasError
from atlas.models import Release, Site
from atlas.repositories.sites import SiteRepository
from atlas.schemas import Page, SiteCreate, SiteRead, SiteUpdate
from atlas.services.audit import AuditService
from atlas.services.recycle import RecycleService

router = APIRouter(prefix="/sites", tags=["站点"])


def site_sizes_subquery() -> Subquery:
    return (
        select(Release.site_id.label("site_id"), func.sum(Release.total_size).label("total_size"))
        .group_by(Release.site_id)
        .subquery()
    )


def site_read(db: Session, site: Site) -> SiteRead:
    total = db.scalar(
        select(func.coalesce(func.sum(Release.total_size), 0)).where(Release.site_id == site.id)
    )
    return SiteRead.model_validate(site).model_copy(update={"total_size": int(total or 0)})


@router.get("", response_model=Page)
def list_sites(
    db: Db,
    user: CurrentUser,
    q: str | None = None,
    status: Literal["all", "active", "inactive"] = "all",
    sort: Literal["updated_at", "name", "size"] = "updated_at",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Page:
    filters = [Site.status != "deleted"]
    if q:
        filters.append(or_(Site.name.contains(q), Site.slug.contains(q)))
    if status == "active":
        filters.append(Site.is_active.is_(True))
    elif status == "inactive":
        filters.append(Site.is_active.is_(False))
    total = int(db.scalar(select(func.count()).select_from(Site).where(*filters)) or 0)
    sizes = site_sizes_subquery()
    size_column = func.coalesce(sizes.c.total_size, 0)
    order: tuple[ColumnElement[Any], ...]
    if sort == "name":
        order = (Site.name.asc(),)
    elif sort == "size":
        order = (size_column.desc(), Site.name.asc())
    else:
        order = (Site.updated_at.desc(),)
    rows = db.execute(
        select(Site, size_column)
        .outerjoin(sizes, sizes.c.site_id == Site.id)
        .where(*filters)
        .order_by(*order)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page(
        items=[
            SiteRead.model_validate(site).model_copy(update={"total_size": int(size or 0)})
            for site, size in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=SiteRead, status_code=201)
def create_site(
    payload: SiteCreate,
    request: Request,
    db: Db,
    user: CurrentUser,
    audit: Annotated[AuditService, Depends(audit_service)],
) -> SiteRead:
    if SiteRepository(db).by_slug(payload.slug, include_deleted=True):
        raise AtlasError(409, "slug_exists", "站点标识已存在")
    site = Site(**payload.model_dump())
    db.add(site)
    db.flush()
    audit.record(
        db,
        request=request,
        actor=user,
        action="site.create",
        resource_type="site",
        resource_id=site.slug,
    )
    return site_read(db, site)


@router.get("/{slug}", response_model=SiteRead)
def get_site(slug: str, db: Db, user: CurrentUser) -> SiteRead:
    site = SiteRepository(db).by_slug(slug)
    if not site:
        raise AtlasError(404, "site_not_found", "站点不存在")
    return site_read(db, site)


@router.patch("/{slug}", response_model=SiteRead)
def update_site(
    slug: str,
    payload: SiteUpdate,
    request: Request,
    db: Db,
    user: CurrentUser,
    audit: Annotated[AuditService, Depends(audit_service)],
) -> SiteRead:
    site = SiteRepository(db).by_slug(slug)
    if not site:
        raise AtlasError(404, "site_not_found", "站点不存在")
    changes = payload.model_dump(exclude_unset=True)
    if "entry_file" in changes and changes["entry_file"]:
        entry = changes["entry_file"].replace("\\", "/").lstrip("/")
        if ".." in entry.split("/"):
            raise AtlasError(422, "invalid_entry", "入口文件路径无效")
        changes["entry_file"] = entry
        if site.active_release_id:
            release = db.get(Release, site.active_release_id)
            storage = request.app.state.storage_service
            if (
                release
                and not (storage.release_root(site.slug, release.rel_path) / entry).is_file()
            ):
                raise AtlasError(409, "entry_missing", "当前版本中不存在该入口文件")
    for key, value in changes.items():
        setattr(site, key, value)
    audit.record(
        db,
        request=request,
        actor=user,
        action="site.update",
        resource_type="site",
        resource_id=site.slug,
        details={"fields": sorted(changes)},
    )
    return site_read(db, site)


@router.delete("/{slug}", status_code=204)
def delete_site(
    slug: str,
    request: Request,
    db: Db,
    user: CurrentUser,
    recycle: Annotated[RecycleService, Depends(recycle_service)],
    audit: Annotated[AuditService, Depends(audit_service)],
) -> None:
    site = SiteRepository(db).by_slug(slug)
    if not site:
        raise AtlasError(404, "site_not_found", "站点不存在")
    item = recycle.trash_site(db, site, user.id)
    db.flush()
    audit.record(
        db,
        request=request,
        actor=user,
        action="site.delete",
        resource_type="site",
        resource_id=slug,
        details={"recycle_id": item.id},
    )
