from __future__ import annotations

import shutil
import tempfile
import zipfile
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.core.config import Settings
from atlas.core.errors import AtlasError
from atlas.models import Release, Site
from atlas.services.storage import (
    StorageService,
    build_manifest,
    resolve_within,
    safe_relative_path,
)

ALLOWED_UPLOADS = {".zip", ".htm", ".html"}


class ReleaseEngine:
    def __init__(self, settings: Settings, storage: StorageService) -> None:
        self.settings = settings
        self.storage = storage

    def publish(
        self,
        db: Session,
        site: Site,
        upload: UploadFile,
        description: str,
        created_by: int,
    ) -> Release:
        suffix = Path(upload.filename or "").suffix.lower()
        if suffix not in ALLOWED_UPLOADS:
            raise AtlasError(400, "unsupported_upload", "只接受 .zip、.htm 或 .html 文件")
        staging = Path(tempfile.mkdtemp(prefix=f"{site.slug}-", dir=self.settings.tmp_dir))
        destination: Path | None = None
        moved = False
        try:
            incoming = staging / f"upload{suffix}"
            self._stream_upload(upload, incoming)
            extracted = staging / "content"
            extracted.mkdir()
            if suffix == ".zip":
                self._extract_zip(incoming, extracted)
            else:
                shutil.copy2(incoming, extracted / "index.html")
            content_root = self._normalized_content_root(extracted)
            manifest, total_size, checksum = build_manifest(content_root)
            if len(manifest) > self.settings.max_files_per_site:
                raise AtlasError(400, "too_many_files", "文件数量超过配置上限")
            if total_size > self.settings.max_unzipped_bytes:
                raise AtlasError(400, "unpacked_too_large", "解压后内容超过配置上限")
            if not (content_root / site.entry_file).is_file():
                raise AtlasError(400, "entry_missing", f"找不到入口文件 {site.entry_file}")
            with self.storage.site_lock(site.slug):
                current_count = int(
                    db.scalar(
                        select(func.count()).select_from(Release).where(Release.site_id == site.id)
                    )
                    or 0
                )
                version = (
                    int(
                        db.scalar(
                            select(func.max(Release.version)).where(Release.site_id == site.id)
                        )
                        or 0
                    )
                    + 1
                )
                rel_path = f"releases/{version}"
                destination = self.storage.release_root(site.slug, rel_path)
                destination.parent.mkdir(parents=True, exist_ok=True)
                if destination.exists():
                    raise AtlasError(409, "release_exists", "版本目录已存在")
                shutil.move(str(content_root), destination)
                moved = True
                release = Release(
                    site_id=site.id,
                    version=version,
                    rel_path=rel_path,
                    file_count=len(manifest),
                    total_size=total_size,
                    checksum=checksum,
                    manifest_json=manifest,
                    description=description.strip(),
                    created_by=created_by,
                )
                db.add(release)
                db.flush()
                site.active_release_id = release.id
                db.flush()
                excess = current_count + 1 - self.settings.max_releases_per_site
                if excess > 0:
                    self._prune_oldest(db, site, needed=excess)
                self.storage.switch_current(site.slug, rel_path)
                return release
        except Exception:
            if moved and destination is not None:
                shutil.rmtree(destination, ignore_errors=True)
            raise
        finally:
            shutil.rmtree(staging, ignore_errors=True)

    def activate(self, site: Site, release: Release) -> None:
        if release.site_id != site.id:
            raise AtlasError(404, "release_not_found", "版本不存在")
        if not self.storage.release_root(site.slug, release.rel_path).is_dir():
            raise AtlasError(409, "release_files_missing", "版本文件已丢失")
        with self.storage.site_lock(site.slug):
            site.active_release_id = release.id
            self.storage.switch_current(site.slug, release.rel_path)

    def delete(self, db: Session, site: Site, release: Release) -> None:
        if site.active_release_id == release.id:
            raise AtlasError(409, "active_release", "不能删除当前在线版本")
        with self.storage.site_lock(site.slug):
            shutil.rmtree(
                self.storage.release_root(site.slug, release.rel_path), ignore_errors=True
            )
            db.delete(release)

    def _prune_oldest(self, db: Session, site: Site, needed: int) -> None:
        candidates = db.scalars(
            select(Release)
            .where(Release.site_id == site.id, Release.id != site.active_release_id)
            .order_by(Release.version.asc())
            .limit(needed)
        ).all()
        if len(candidates) < needed:
            raise AtlasError(409, "release_limit", "版本数已达上限，且没有可剪枝的旧版本")
        for release in candidates:
            shutil.rmtree(
                self.storage.release_root(site.slug, release.rel_path), ignore_errors=True
            )
            db.delete(release)
        db.flush()

    def _stream_upload(self, upload: UploadFile, target: Path) -> None:
        size = 0
        upload.file.seek(0)
        with target.open("wb") as handle:
            while chunk := upload.file.read(1024 * 1024):
                size += len(chunk)
                if size > self.settings.max_upload_bytes:
                    raise AtlasError(413, "upload_too_large", "上传文件超过配置上限")
                handle.write(chunk)

    def _extract_zip(self, archive_path: Path, destination: Path) -> None:
        total = 0
        files = 0
        try:
            archive = zipfile.ZipFile(archive_path)
        except zipfile.BadZipFile as exc:
            raise AtlasError(400, "invalid_zip", "ZIP 文件已损坏") from exc
        with archive:
            for member in archive.infolist():
                path = safe_relative_path(member.filename)
                if self.storage.reject_zip_symlink(member.external_attr):
                    raise AtlasError(400, "zip_symlink", "ZIP 内不允许符号链接")
                if member.is_dir():
                    continue
                files += 1
                total += member.file_size
                if files > self.settings.max_files_per_site:
                    raise AtlasError(400, "too_many_files", "ZIP 文件数量超过配置上限")
                if total > self.settings.max_unzipped_bytes:
                    raise AtlasError(400, "unpacked_too_large", "ZIP 解压大小超过配置上限")
                target = resolve_within(destination, path)
                target.parent.mkdir(parents=True, exist_ok=True)
                try:
                    with archive.open(member) as source, target.open("wb") as output:
                        shutil.copyfileobj(source, output)
                except zipfile.BadZipFile as exc:
                    raise AtlasError(400, "invalid_zip", "ZIP 内容与校验信息不一致") from exc

    @staticmethod
    def _normalized_content_root(root: Path) -> Path:
        if (root / "index.html").is_file():
            return root
        children = [path for path in root.iterdir() if path.name != "__MACOSX"]
        if len(children) == 1 and children[0].is_dir() and (children[0] / "index.html").is_file():
            return children[0]
        raise AtlasError(400, "entry_missing", "ZIP 根目录或唯一顶层目录必须包含 index.html")
