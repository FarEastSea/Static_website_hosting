from __future__ import annotations

import shutil
import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.core.config import Settings
from atlas.core.errors import AtlasError
from atlas.db.base import utcnow
from atlas.models import RecycleItem, Release, Site
from atlas.services.storage import StorageService, directory_size


class RecycleService:
    def __init__(self, settings: Settings, storage: StorageService) -> None:
        self.settings = settings
        self.storage = storage

    def trash_site(self, db: Session, site: Site, deleted_by: int) -> RecycleItem:
        source = self.storage.site_root(site.slug)
        relative = f"recycle/{uuid.uuid4().hex}"
        target = self.settings.storage_dir / relative
        with self.storage.site_lock(site.slug):
            if source.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(source), target)
        site.status = "deleted"
        site.is_active = False
        site.deleted_at = utcnow()
        snapshot = {
            "site_id": site.id,
            "slug": site.slug,
            "name": site.name,
            "active_release_id": site.active_release_id,
        }
        item = RecycleItem(
            kind="site",
            slug=site.slug,
            site_snapshot_json=snapshot,
            rel_path=relative,
            size_bytes=directory_size(target) if target.exists() else 0,
            deleted_by=deleted_by,
            purge_after=utcnow() + timedelta(days=self.settings.recycle_retention_days),
        )
        db.add(item)
        return item

    def restore(self, db: Session, item: RecycleItem) -> Site:
        if item.kind != "site":
            raise AtlasError(409, "legacy_recycle", "旧版回收项只能永久清理，不能自动恢复")
        site_id = item.site_snapshot_json.get("site_id")
        site = db.get(Site, site_id)
        if not site or site.status != "deleted":
            raise AtlasError(409, "restore_conflict", "原站点记录不存在或已恢复")
        source = self.settings.storage_dir / item.rel_path
        target = self.storage.site_root(site.slug)
        if not source.is_dir() or target.exists():
            raise AtlasError(409, "restore_conflict", "回收文件不存在或目标目录已占用")
        shutil.move(str(source), target)
        site.status = "active"
        site.is_active = True
        site.deleted_at = None
        active = db.get(Release, site.active_release_id) if site.active_release_id else None
        if active:
            self.storage.switch_current(site.slug, active.rel_path)
        db.delete(item)
        return site

    def purge(self, db: Session, item: RecycleItem) -> None:
        shutil.rmtree(self.settings.storage_dir / item.rel_path, ignore_errors=True)
        if item.kind == "site":
            site_id = item.site_snapshot_json.get("site_id")
            site = db.get(Site, site_id)
            if site and site.status == "deleted":
                site.active_release_id = None
                db.flush()
                db.delete(site)
        db.delete(item)

    def purge_expired(self, db: Session) -> int:
        items = db.scalars(select(RecycleItem).where(RecycleItem.purge_after <= utcnow())).all()
        for item in items:
            self.purge(db, item)
        return len(items)
