from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from atlas.api.deps import CurrentAdmin, Db
from atlas.models import AuditLog
from atlas.schemas import AuditRead, Page

router = APIRouter(prefix="/audit", tags=["审计"])


@router.get("", response_model=Page)
def list_audit(
    db: Db,
    admin: CurrentAdmin,
    actor: str | None = None,
    action: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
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
    logs = db.scalars(
        select(AuditLog)
        .where(*filters)
        .order_by(AuditLog.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return Page(
        items=[AuditRead.model_validate(log) for log in logs],
        total=total,
        page=page,
        page_size=page_size,
    )
