from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import stat
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import Any

from atlas.core.config import Settings
from atlas.core.errors import AtlasError

logger = logging.getLogger("atlas.storage")


def safe_relative_path(value: str) -> PurePosixPath:
    path = PurePosixPath(value.replace("\\", "/"))
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise AtlasError(400, "unsafe_path", "文件路径不安全")
    return path


def build_manifest(root: Path) -> tuple[list[dict[str, Any]], int, str]:
    manifest: list[dict[str, Any]] = []
    total = 0
    aggregate = hashlib.sha256()
    for file_path in sorted(path for path in root.rglob("*") if path.is_file()):
        relative = file_path.relative_to(root).as_posix()
        size = file_path.stat().st_size
        digest = hashlib.sha256()
        with file_path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        file_digest = digest.hexdigest()
        manifest.append({"path": relative, "size": size, "sha256": file_digest})
        aggregate.update(relative.encode("utf-8"))
        aggregate.update(b"\0")
        aggregate.update(file_digest.encode("ascii"))
        total += size
    return manifest, total, aggregate.hexdigest()


def directory_size(root: Path) -> int:
    return sum(path.stat().st_size for path in root.rglob("*") if path.is_file())


def hardlink_or_copy_tree(source: Path, destination: Path) -> str:
    destination.mkdir(parents=True, exist_ok=True)
    mode = "hardlink"
    for source_path in source.rglob("*"):
        relative = source_path.relative_to(source)
        target = destination / relative
        if source_path.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.link(source_path, target)
        except OSError:
            shutil.copy2(source_path, target)
            mode = "copy"
    return mode


class StorageService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def site_root(self, slug: str) -> Path:
        return self.settings.sites_dir / slug

    def release_root(self, slug: str, rel_path: str) -> Path:
        safe = safe_relative_path(rel_path)
        path = (self.site_root(slug) / Path(*safe.parts)).resolve()
        try:
            path.relative_to(self.site_root(slug).resolve())
        except ValueError as exc:
            raise AtlasError(400, "unsafe_path", "版本路径越界") from exc
        return path

    @contextmanager
    def site_lock(self, slug: str, timeout: float = 10) -> Iterator[None]:
        lock_path = self.settings.locks_dir / f"{slug}.lock"
        deadline = time.monotonic() + timeout
        descriptor: int | None = None
        while descriptor is None:
            try:
                descriptor = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(descriptor, str(os.getpid()).encode("ascii"))
            except FileExistsError:
                if time.monotonic() >= deadline:
                    raise AtlasError(409, "site_locked", "站点正在执行其他操作") from None
                time.sleep(0.05)
        try:
            yield
        finally:
            os.close(descriptor)
            lock_path.unlink(missing_ok=True)

    def switch_current(self, slug: str, rel_path: str) -> None:
        site_root = self.site_root(slug)
        current = site_root / "current"
        temporary = site_root / ".current-next"
        temporary.unlink(missing_ok=True)
        target = Path(rel_path)
        try:
            temporary.symlink_to(target, target_is_directory=True)
            os.replace(temporary, current)
        except OSError as exc:
            temporary.unlink(missing_ok=True)
            logger.warning("无法更新 %s 的 current 符号链接：%s", slug, exc)

    def resolve_public_file(
        self, slug: str, rel_path: str, requested: str, entry_file: str, spa: bool
    ) -> Path:
        root = self.release_root(slug, rel_path)
        request_path = requested or entry_file
        safe = safe_relative_path(request_path)
        candidate = (root / Path(*safe.parts)).resolve()
        try:
            candidate.relative_to(root.resolve())
        except ValueError as exc:
            raise AtlasError(404, "not_found", "文件不存在") from exc
        if candidate.is_dir():
            candidate = candidate / "index.html"
        if candidate.is_file():
            return candidate
        fallback = root / entry_file
        if spa and fallback.is_file():
            return fallback
        raise AtlasError(404, "not_found", "文件不存在")

    def write_migration_metadata(self, root: Path, metadata: dict[str, Any]) -> None:
        (root / ".atlas-migration.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    @staticmethod
    def reject_zip_symlink(mode: int) -> bool:
        return stat.S_ISLNK(mode >> 16)
