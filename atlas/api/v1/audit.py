from datetime import datetime

from sqlalchemy import func, select

from atlas.api.deps import CurrentAdmin, Db
from atlas.models import AuditLog
from atlas.schemas import Page

router_prefix = "/audit"

from fastapi import APIRouter  # noqa: E402

router = APIRouter(prefix=router_prefix, tags=["审计"])


@router.get("", response_model=Page)
def list_audit(
    db: Db,
    admin: CurrentAdmin,
    actor: str | None = None,
    action: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    page: int = 1,
    page_size: int = 20,
) -> Page:
    filters = []
    if actor:
        filters.append(AuditLog.actor_name.contains(actor))
    if action:
        filters.append(AuditLog.action == action)
    if start:
        filters.append(AuditLog.created_at >= start)
    if end:
        filters.append(AuditLog.created_at <= end)
    total = int(db.scalar(select(func.count()).select_from(AuditLog).where(*filters)) or 0)
    logs = list(
        db.scalars(
            select(AuditLog)
            .where(*filters)
            .order_by(AuditLog.created_at.desc())
            .offset(max(0, page - 1) * page_size)
            .limit(min(100, page_size))
        )
    )
    items = [
        {
            "id": log.id,
            "actor_id": log.actor_id,
            "actor_name": log.actor_name,
            "action": log.action,
            "resource_type": log.resource_type,
            "resource_id": log.resource_id,
            "result": log.result,
            "ip_address": log.ip_address,
            "request_id": log.request_id,
            "details_json": log.details_json,
            "created_at": log.created_at,
        }
        for log in logs
    ]
    return Page(items=items, total=total, page=page, page_size=page_size)
