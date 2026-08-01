from __future__ import annotations

import json
import logging
import re
import shutil
import sqlite3
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from atlas.core.config import Settings
from atlas.core.security import PBKDF2
from atlas.db.migrate import upgrade_database
from atlas.db.session import create_database_engine, create_session_factory
from atlas.models import AuditLog, RecycleItem, Release, Site, User
from atlas.services.storage import (
    StorageService,
    build_manifest,
    directory_size,
    hardlink_or_copy_tree,
)

logger = logging.getLogger("atlas.migration")
TIMESTAMP_PATTERN = re.compile(r"(?P<timestamp>\d{8}_\d{6}|\d{10,13})$")


class MigrationError(RuntimeError):
    pass


@dataclass
class MigrationReport:
    started_at: str
    legacy_data: str
    dry_run: bool
    status: str = "running"
    counts: dict[str, int] = field(default_factory=dict)
    storage_modes: dict[str, int] = field(default_factory=lambda: {"hardlink": 0, "copy": 0})
    discarded_site_links: dict[str, Any] = field(default_factory=lambda: {"count": 0, "items": []})
    archived_config: dict[str, dict[str, Any]] = field(default_factory=dict)
    validations: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    completed_at: str | None = None
    report_path: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "legacy_data": self.legacy_data,
            "dry_run": self.dry_run,
            "status": self.status,
            "counts": self.counts,
            "storage_modes": self.storage_modes,
            "discarded_site_links": self.discarded_site_links,
            "archived_config": self.archived_config,
            "validations": self.validations,
            "warnings": self.warnings,
            "errors": self.errors,
            "report_path": self.report_path,
        }


def _now() -> datetime:
    return datetime.now(UTC)


def _parse_datetime(value: Any, default: datetime | None = None) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif value:
        try:
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            parsed = default or _now()
    else:
        parsed = default or _now()
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed


def _table_exists(connection: sqlite3.Connection, name: str) -> bool:
    return (
        connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
        is not None
    )


def _rows(connection: sqlite3.Connection, table: str) -> list[sqlite3.Row]:
    if not _table_exists(connection, table):
        return []
    return list(connection.execute(f'SELECT * FROM "{table}"'))


def _row_value(row: sqlite3.Row, key: str, default: Any = None) -> Any:
    return dict(row).get(key, default)


def _snapshot_database(legacy_data: Path, temporary_root: Path) -> Path:
    source = legacy_data / "app.db"
    if not source.is_file():
        raise MigrationError(f"未找到旧数据库：{source}")
    snapshot_dir = temporary_root / f"legacy-snapshot-{uuid.uuid4().hex}"
    snapshot_dir.mkdir(parents=True)
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(f"{source}{suffix}")
        if candidate.exists():
            shutil.copy2(candidate, snapshot_dir / candidate.name)
    snapshot = snapshot_dir / "app.db"
    snapshot.chmod(0o444)
    return snapshot


def _open_snapshot(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only=ON")
    return connection


def _safe_json(value: Any) -> dict[str, Any]:
    if not value:
        return {}
    try:
        parsed = json.loads(str(value))
        return parsed if isinstance(parsed, dict) else {"legacy_value": parsed}
    except json.JSONDecodeError:
        return {"legacy_raw": str(value)}


def _write_report(settings: Settings, report: MigrationReport) -> Path:
    report.completed_at = report.completed_at or _now().isoformat()
    timestamp = datetime.fromisoformat(report.started_at).strftime("%Y%m%d-%H%M%S-%f")
    path = settings.data_dir / f"migration-report-{timestamp}.json"
    report.report_path = str(path)
    path.write_text(json.dumps(report.as_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    log_path = path.with_suffix(".log")
    lines = [
        f"Atlas v1 数据迁移：{report.status}",
        f"旧数据目录：{report.legacy_data}",
        f"开始：{report.started_at}",
        f"结束：{report.completed_at}",
        "计数：" + ", ".join(f"{key}={value}" for key, value in report.counts.items()),
        f"丢弃 site_links：{report.discarded_site_links['count']}",
    ]
    lines.extend(f"警告：{item}" for item in report.warnings)
    lines.extend(f"错误：{item}" for item in report.errors)
    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _inspect_legacy(connection: sqlite3.Connection, report: MigrationReport) -> None:
    users = _rows(connection, "users")
    sites = _rows(connection, "sites")
    releases = _rows(connection, "site_releases")
    audits = _rows(connection, "audit_logs")
    links = _rows(connection, "site_links")
    report.counts.update(
        {
            "legacy_users": len(users),
            "legacy_sites": len(sites),
            "legacy_releases": len(releases),
            "legacy_audit_logs": len(audits),
        }
    )
    report.discarded_site_links = {
        "count": len(links),
        "items": [dict(row) for row in links],
    }
    for row in sites:
        config = _safe_json(_row_value(row, "config_json"))
        extras = {key: value for key, value in config.items() if key != "entry_file"}
        if extras:
            report.archived_config[str(row["slug"])] = extras


def _migrate_users(db: Session, rows: list[sqlite3.Row], report: MigrationReport) -> dict[int, int]:
    id_map: dict[int, int] = {}
    for row in rows:
        username = str(row["username"])
        user = db.scalar(select(User).where(User.username == username))
        role = str(_row_value(row, "role", "admin") or "admin")
        if role not in {"admin", "editor"}:
            role = "admin" if bool(row["is_admin"]) else "editor"
        legacy_hash = f"{row['salt']}${row['password_hash']}"
        values = {
            "display_name": username,
            "password_hash": legacy_hash,
            "password_algo": PBKDF2,
            "role": role,
            "is_active": bool(row["is_active"]),
            "created_at": _parse_datetime(row["created_at"]),
            "updated_at": _parse_datetime(row["updated_at"]),
        }
        if user is None:
            requested_id: int | None = int(row["id"])
            if db.get(User, requested_id) is not None:
                requested_id = None
            user = User(id=requested_id, username=username, **values)
            db.add(user)
        else:
            for key, value in values.items():
                setattr(user, key, value)
        db.flush()
        id_map[int(row["id"])] = user.id
    report.counts["migrated_users"] = len(rows)
    return id_map


def _migrate_sites(
    db: Session, rows: list[sqlite3.Row], report: MigrationReport
) -> dict[int, Site]:
    site_map: dict[int, Site] = {}
    for row in rows:
        slug = str(row["slug"])
        config = _safe_json(_row_value(row, "config_json"))
        entry_file = str(config.get("entry_file") or row["entry_file"] or "index.html")
        status = str(_row_value(row, "status", "active") or "active")
        if _row_value(row, "deleted_at"):
            status = "deleted"
        values = {
            "name": str(row["name"]),
            "description": str(row["description"] or ""),
            "entry_file": entry_file,
            "not_found_mode": "404",
            "is_active": bool(row["is_active"]) and status != "deleted",
            "status": "deleted" if status == "deleted" else "active",
            "deleted_at": _parse_datetime(row["deleted_at"]) if row["deleted_at"] else None,
            "created_at": _parse_datetime(row["created_at"]),
            "updated_at": _parse_datetime(row["updated_at"]),
        }
        site = db.scalar(select(Site).where(Site.slug == slug))
        if site is None:
            requested_id: int | None = int(row["id"])
            if db.get(Site, requested_id) is not None:
                requested_id = None
            site = Site(id=requested_id, slug=slug, **values)
            db.add(site)
        else:
            for key, value in values.items():
                setattr(site, key, value)
        db.flush()
        site_map[int(row["id"])] = site
    report.counts["migrated_sites"] = len(rows)
    return site_map


def _legacy_release_source(legacy_data: Path, site: Site, row: sqlite3.Row) -> Path:
    configured = Path(str(row["storage_path"]))
    if configured.is_dir():
        return configured
    return legacy_data / "sites" / site.slug / "releases" / str(row["version"])


def _copy_release(
    source: Path,
    destination: Path,
    report: MigrationReport,
) -> None:
    if destination.exists():
        return
    if not source.is_dir():
        raise MigrationError(f"旧版本目录不存在：{source}")
    mode = hardlink_or_copy_tree(source, destination)
    report.storage_modes[mode] += 1


def _upsert_release(
    db: Session,
    site: Site,
    version: int,
    destination: Path,
    description: str,
    created_by: int | None,
    created_at: datetime,
    legacy_id: int | None = None,
) -> Release:
    manifest, total_size, checksum = build_manifest(destination)
    release = db.scalar(
        select(Release).where(Release.site_id == site.id, Release.version == version)
    )
    values = {
        "rel_path": f"releases/{version}",
        "file_count": len(manifest),
        "total_size": total_size,
        "checksum": checksum,
        "manifest_json": manifest,
        "description": description,
        "created_by": created_by,
        "created_at": created_at,
    }
    if release is None:
        requested_id = legacy_id
        if requested_id is not None and db.get(Release, requested_id) is not None:
            requested_id = None
        release = Release(id=requested_id, site_id=site.id, version=version, **values)
        db.add(release)
    else:
        for key, value in values.items():
            setattr(release, key, value)
    db.flush()
    return release


def _fallback_source(legacy_data: Path, row: sqlite3.Row, site: Site) -> Path | None:
    candidates = [Path(str(row["root_dir"])), legacy_data / "sites" / site.slug / "current"]
    for candidate in candidates:
        if candidate.is_dir() and any(path.is_file() for path in candidate.rglob("*")):
            return candidate
    return None


def _migrate_releases(
    db: Session,
    legacy_data: Path,
    storage: StorageService,
    site_rows: list[sqlite3.Row],
    release_rows: list[sqlite3.Row],
    site_map: dict[int, Site],
    user_map: dict[int, int],
    report: MigrationReport,
) -> int:
    by_site: dict[int, list[sqlite3.Row]] = {}
    for row in release_rows:
        by_site.setdefault(int(row["site_id"]), []).append(row)
    migrated = 0
    fallback_count = 0
    for site_row in site_rows:
        legacy_site_id = int(site_row["id"])
        site = site_map[legacy_site_id]
        rows = by_site.get(legacy_site_id, [])
        candidates: list[tuple[Release, str]] = []
        for row in rows:
            version = int(row["version"])
            destination = storage.release_root(site.slug, f"releases/{version}")
            _copy_release(_legacy_release_source(legacy_data, site, row), destination, report)
            creator = (
                user_map.get(int(row["created_by"])) if row["created_by"] is not None else None
            )
            release = _upsert_release(
                db,
                site,
                version,
                destination,
                str(row["description"] or ""),
                creator,
                _parse_datetime(row["created_at"]),
                int(row["id"]),
            )
            candidates.append((release, str(row["status"] or "")))
            migrated += 1
        if not rows:
            source = _fallback_source(legacy_data, site_row, site)
            if source:
                destination = storage.release_root(site.slug, "releases/1")
                _copy_release(source, destination, report)
                release = _upsert_release(
                    db,
                    site,
                    1,
                    destination,
                    "由 v1 无版本站点合成",
                    None,
                    _parse_datetime(site_row["created_at"]),
                )
                candidates.append((release, "active"))
                migrated += 1
                fallback_count += 1
        if candidates:
            active = [release for release, status in candidates if status == "active"]
            selected = max(
                active or [item[0] for item in candidates], key=lambda item: item.version
            )
            site.active_release_id = selected.id
            storage.switch_current(site.slug, selected.rel_path)
    report.counts["fallback_releases"] = fallback_count
    report.counts["migrated_releases"] = migrated
    return fallback_count


def _recycle_timestamp(path: Path) -> datetime:
    match = TIMESTAMP_PATTERN.search(path.name)
    if match:
        value = match.group("timestamp")
        try:
            if "_" in value:
                return datetime.strptime(value, "%Y%m%d_%H%M%S").replace(tzinfo=UTC)
            timestamp = int(value) / (1000 if len(value) == 13 else 1)
            return datetime.fromtimestamp(timestamp, UTC)
        except (ValueError, OSError):
            pass
    return datetime.fromtimestamp(path.stat().st_mtime, UTC)


def _recycle_slug(name: str) -> str:
    match = TIMESTAMP_PATTERN.search(name)
    prefix = name[: match.start()].rstrip("_") if match else name
    return prefix.removesuffix("_site")


def _migrate_recycle(
    db: Session,
    legacy_data: Path,
    settings: Settings,
    report: MigrationReport,
) -> None:
    root = legacy_data / "recycle_bin"
    count = 0
    if root.is_dir():
        for source in sorted(path for path in root.iterdir() if path.is_dir()):
            identifier = uuid.uuid5(uuid.NAMESPACE_URL, str(source.resolve())).hex
            rel_path = f"recycle/{identifier}"
            destination = settings.storage_dir / rel_path
            if not destination.exists():
                mode = hardlink_or_copy_tree(source, destination)
                report.storage_modes[mode] += 1
            deleted_at = _recycle_timestamp(source)
            item = db.scalar(select(RecycleItem).where(RecycleItem.rel_path == rel_path))
            if item is None:
                db.add(
                    RecycleItem(
                        kind="legacy",
                        slug=_recycle_slug(source.name),
                        site_snapshot_json={"legacy_source": str(source)},
                        rel_path=rel_path,
                        size_bytes=directory_size(destination),
                        deleted_at=deleted_at,
                        purge_after=deleted_at + timedelta(days=settings.recycle_retention_days),
                    )
                )
            count += 1
    report.counts["migrated_recycle_items"] = count


def _migrate_audit(
    db: Session, rows: list[sqlite3.Row], users: dict[str, User], report: MigrationReport
) -> None:
    existing = {
        int(log.details_json["legacy_id"])
        for log in db.scalars(select(AuditLog))
        if log.details_json.get("migration_source") == "v1" and "legacy_id" in log.details_json
    }
    for row in rows:
        legacy_id = int(row["id"])
        if legacy_id in existing:
            continue
        actor_name = str(row["actor"] or "system")
        actor = users.get(actor_name)
        details = _safe_json(row["details"])
        details.update({"migration_source": "v1", "legacy_id": legacy_id})
        db.add(
            AuditLog(
                actor_id=actor.id if actor else None,
                actor_name=actor_name,
                action=str(row["action"]),
                resource_type=str(row["resource_type"]),
                resource_id=str(row["resource_id"]) if row["resource_id"] is not None else None,
                result=str(row["result"]),
                ip_address=row["ip_address"],
                request_id=row["request_id"],
                details_json=details,
                created_at=_parse_datetime(row["created_at"]),
            )
        )
    report.counts["migrated_audit_logs"] = len(rows)


def _validate(
    db: Session,
    legacy_counts: dict[str, int],
    expected_releases: int,
    storage: StorageService,
    report: MigrationReport,
) -> None:
    actual = {
        "users": int(db.scalar(select(func.count()).select_from(User)) or 0),
        "sites": int(db.scalar(select(func.count()).select_from(Site)) or 0),
        "releases": int(db.scalar(select(func.count()).select_from(Release)) or 0),
    }
    expected = {
        "users": legacy_counts["legacy_users"],
        "sites": legacy_counts["legacy_sites"],
        "releases": expected_releases,
    }
    for key, expected_value in expected.items():
        passed = actual[key] == expected_value
        report.validations.append(
            {
                "name": f"{key}_count",
                "expected": expected_value,
                "actual": actual[key],
                "passed": passed,
            }
        )
        if not passed:
            raise MigrationError(f"{key} 数量不一致：期望 {expected_value}，实际 {actual[key]}")
    for site in db.scalars(select(Site).where(Site.is_active.is_(True))):
        release = db.get(Release, site.active_release_id) if site.active_release_id else None
        entry = (
            storage.release_root(site.slug, release.rel_path) / site.entry_file if release else None
        )
        passed = bool(entry and entry.is_file())
        report.validations.append(
            {"name": "active_site_entry", "site": site.slug, "entry": str(entry), "passed": passed}
        )
        if not passed:
            raise MigrationError(f"活动站点 {site.slug} 无法解析入口文件 {site.entry_file}")


def _perform_migration(
    connection: sqlite3.Connection,
    legacy_data: Path,
    settings: Settings,
    factory: sessionmaker[Session],
    report: MigrationReport,
) -> None:
    user_rows = _rows(connection, "users")
    site_rows = _rows(connection, "sites")
    release_rows = _rows(connection, "site_releases")
    with factory() as db:
        try:
            user_map = _migrate_users(db, user_rows, report)
            site_map = _migrate_sites(db, site_rows, report)
            storage = StorageService(settings)
            fallback = _migrate_releases(
                db,
                legacy_data,
                storage,
                site_rows,
                release_rows,
                site_map,
                user_map,
                report,
            )
            _migrate_recycle(db, legacy_data, settings, report)
            users = {user.username: user for user in db.scalars(select(User))}
            _migrate_audit(db, _rows(connection, "audit_logs"), users, report)
            db.flush()
            _validate(
                db,
                report.counts,
                len(release_rows) + fallback,
                storage,
                report,
            )
            db.commit()
        except Exception:
            db.rollback()
            raise


def migrate_legacy(
    settings: Settings,
    legacy_data: Path,
    *,
    dry_run: bool = False,
) -> MigrationReport:
    legacy_data = legacy_data.resolve()
    settings.ensure_directories()
    report = MigrationReport(
        started_at=_now().isoformat(),
        legacy_data=str(legacy_data),
        dry_run=dry_run,
    )
    engine = None
    try:
        snapshot = _snapshot_database(legacy_data, settings.tmp_dir)
        with _open_snapshot(snapshot) as connection:
            _inspect_legacy(connection, report)
            if dry_run:
                report.status = "dry-run"
            else:
                upgrade_database(settings.database_path)
                engine = create_database_engine(settings)
                factory = create_session_factory(engine)
                _perform_migration(connection, legacy_data, settings, factory, report)
                report.status = "success"
    except Exception as exc:
        report.status = "failed"
        report.errors.append(str(exc))
        _write_report(settings, report)
        if isinstance(exc, MigrationError):
            raise
        raise MigrationError(str(exc)) from exc
    finally:
        if engine is not None:
            engine.dispose()
    _write_report(settings, report)
    logger.info("v1 数据迁移完成：%s", report.report_path)
    return report
