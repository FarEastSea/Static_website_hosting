from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import stat
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import Any

from atlas.core.config import Settings
from atlas.core.errors import AtlasError

logger = logging.getLogger("atlas.storage")

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl


def safe_relative_path(value: str) -> PurePosixPath:
    path = PurePosixPath(value.replace("\\", "/"))
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise AtlasError(400, "unsafe_path", "文件路径不安全")
    # 任意层级盘符都会改变 Windows joinpath 语义；Windows 还须拒绝 ADS。
    if any(re.match(r"^[A-Za-z]:", part) for part in path.parts) or (
        os.name == "nt" and any(":" in part for part in path.parts)
    ):
        raise AtlasError(400, "unsafe_path", "文件路径不安全")
    return path


def resolve_within(root: Path, relative: PurePosixPath) -> Path:
    candidate = root.joinpath(*relative.parts)
    try:
        candidate.resolve().relative_to(root.resolve())
    except ValueError as exc:
        raise AtlasError(400, "unsafe_path", "文件路径越界") from exc
    return candidate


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
        return resolve_within(self.site_root(slug), safe_relative_path(rel_path)).resolve()

    @contextmanager
    def site_lock(self, slug: str, timeout: float = 10) -> Iterator[None]:
        # 内核锁随进程退出释放；锁文件保留，避免 unlink 后不同进程锁住不同 inode。
        lock_path = self.settings.locks_dir / f"{slug}.lock"
        descriptor = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        deadline = time.monotonic() + timeout
        acquired = False
        try:
            while not acquired:
                try:
                    if sys.platform == "win32":
                        msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
                    else:
                        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    acquired = True
                except OSError as exc:
                    if exc.errno not in {11, 13, 35, 36}:
                        raise
                    if time.monotonic() >= deadline:
                        raise AtlasError(409, "site_locked", "站点正在执行其他操作") from exc
                    time.sleep(0.05)
            yield
        finally:
            if acquired:
                if sys.platform == "win32":
                    msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(descriptor, fcntl.LOCK_UN)
            os.close(descriptor)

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
