from datetime import UTC, timedelta

from fastapi import APIRouter
from sqlalchemy import func, select

from atlas.api.deps import CurrentUser, Db
from atlas.db.base import utcnow
from atlas.models import AuditLog, Release, Site
from atlas.schemas import AuditRead, OverviewRead

router = APIRouter(prefix="/overview", tags=["概览"])

TREND_DAYS = 8
RECENT_AUDIT_LIMIT = 8


@router.get("", response_model=OverviewRead)
def get_overview(db: Db, user: CurrentUser) -> OverviewRead:
    visible = Site.status != "deleted"
    site_count = int(db.scalar(select(func.count()).select_from(Site).where(visible)) or 0)
    active_site_count = int(
        db.scalar(select(func.count()).select_from(Site).where(visible, Site.is_active.is_(True)))
        or 0
    )
    release_count = int(
        db.scalar(
            select(func.count())
            .select_from(Release)
            .join(Site, Release.site_id == Site.id)
            .where(visible)
        )
        or 0
    )
    total_size = int(
        db.scalar(
            select(func.coalesce(func.sum(Release.total_size), 0))
            .join(Site, Release.site_id == Site.id)
            .where(visible)
        )
        or 0
    )
    # 只回传近几天的发布时间点，让前端按浏览器本地时区分桶。
    since = utcnow() - timedelta(days=TREND_DAYS)
    recent_release_dates = list(
        db.scalars(
            select(Release.created_at)
            .join(Site, Release.site_id == Site.id)
            .where(visible, Release.created_at >= since)
            .order_by(Release.created_at.desc())
        )
    )
    recent_audit = db.scalars(
        select(AuditLog).order_by(AuditLog.created_at.desc()).limit(RECENT_AUDIT_LIMIT)
    )
    return OverviewRead(
        site_count=site_count,
        active_site_count=active_site_count,
        release_count=release_count,
        total_size=total_size,
        recent_release_dates=[
            date.replace(tzinfo=UTC) if date.tzinfo is None else date
            for date in recent_release_dates
        ],
        recent_audit=[AuditRead.model_validate(log) for log in recent_audit],
    )
