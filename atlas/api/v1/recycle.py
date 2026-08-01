from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select

from atlas.api.deps import CurrentUser, Db, audit_service, recycle_service
from atlas.core.errors import AtlasError
from atlas.models import RecycleItem, Site
from atlas.schemas import RecycleRead, SiteRead
from atlas.services.audit import AuditService
from atlas.services.recycle import RecycleService

router = APIRouter(prefix="/recycle", tags=["回收站"])


@router.get("", response_model=list[RecycleRead])
def list_recycle(db: Db, user: CurrentUser) -> list[RecycleItem]:
    return list(db.scalars(select(RecycleItem).order_by(RecycleItem.deleted_at.desc())))


@router.post("/{item_id}/restore", response_model=SiteRead)
def restore(
    item_id: int,
    request: Request,
    db: Db,
    user: CurrentUser,
    recycle: Annotated[RecycleService, Depends(recycle_service)],
    audit: Annotated[AuditService, Depends(audit_service)],
) -> Site:
    item = db.get(RecycleItem, item_id)
    if not item:
        raise AtlasError(404, "recycle_not_found", "回收项不存在")
    site = recycle.restore(db, item)
    audit.record(
        db,
        request=request,
        actor=user,
        action="recycle.restore",
        resource_type="site",
        resource_id=site.slug,
    )
    return site


@router.delete("/{item_id}", status_code=204)
def purge(
    item_id: int,
    request: Request,
    db: Db,
    user: CurrentUser,
    recycle: Annotated[RecycleService, Depends(recycle_service)],
    audit: Annotated[AuditService, Depends(audit_service)],
) -> None:
    item = db.get(RecycleItem, item_id)
    if not item:
        raise AtlasError(404, "recycle_not_found", "回收项不存在")
    slug = item.slug
    recycle.purge(db, item)
    audit.record(
        db,
        request=request,
        actor=user,
        action="recycle.purge",
        resource_type="site",
        resource_id=slug,
    )
