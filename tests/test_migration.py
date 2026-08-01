from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from atlas.core.config import Settings
from atlas.core.security import PasswordService
from atlas.db.session import create_database_engine, create_session_factory
from atlas.main import create_app
from atlas.migration import MigrationError, migrate_legacy
from atlas.models import AuditLog, RecycleItem, Release, Site, User
from tests.fixtures.generate_v1_data import generate_v1_data


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_migration_is_complete_read_only_and_idempotent(tmp_path: Path) -> None:
    legacy = generate_v1_data(tmp_path / "legacy-data")
    old_database_hash = file_digest(legacy / "app.db")
    old_files = sorted(
        (path.relative_to(legacy).as_posix(), file_digest(path))
        for path in legacy.rglob("*")
        if path.is_file()
    )
    settings = Settings(data_dir=tmp_path / "atlas-data", recycle_retention_days=9)
    report = migrate_legacy(settings, legacy)
    assert report.status == "success"
    assert report.errors == []
    assert report.counts["migrated_users"] == 2
    assert report.counts["migrated_sites"] == 3
    assert report.counts["migrated_releases"] == 4
    assert report.counts["fallback_releases"] == 1
    assert report.discarded_site_links["count"] == 1
    assert report.archived_config["alpha"] == {"theme": "legacy"}
    assert Path(report.report_path or "").is_file()

    engine = create_database_engine(settings)
    factory = create_session_factory(engine)
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(User)) == 2
        assert db.scalar(select(func.count()).select_from(Site)) == 3
        assert db.scalar(select(func.count()).select_from(Release)) == 4
        assert db.scalar(select(func.count()).select_from(AuditLog)) == 2
        assert db.scalar(select(func.count()).select_from(RecycleItem)) == 1
        alpha = db.scalar(select(Site).where(Site.slug == "alpha"))
        assert alpha is not None
        active = db.get(Release, alpha.active_release_id)
        assert active is not None and active.version == 2
        assert active.rel_path == "releases/2"
        assert not Path(active.rel_path).is_absolute()
        assert active.file_count == 2
        assert [item["path"] for item in active.manifest_json] == ["assets/app.js", "index.html"]
        legacy_site = db.scalar(select(Site).where(Site.slug == "legacy-site"))
        assert legacy_site is not None
        fallback = db.get(Release, legacy_site.active_release_id)
        assert fallback is not None and fallback.version == 1
        assert (settings.sites_dir / legacy_site.slug / fallback.rel_path / "index.html").is_file()
        admin = db.scalar(select(User).where(User.username == "admin"))
        assert admin is not None
        assert PasswordService().verify("legacy-password", admin.password_hash, admin.password_algo)
    engine.dispose()

    second = migrate_legacy(settings, legacy)
    assert second.status == "success"
    engine = create_database_engine(settings)
    with create_session_factory(engine)() as db:
        assert db.scalar(select(func.count()).select_from(User)) == 2
        assert db.scalar(select(func.count()).select_from(Site)) == 3
        assert db.scalar(select(func.count()).select_from(Release)) == 4
        assert db.scalar(select(func.count()).select_from(AuditLog)) == 2
        inspector = sqlite3.connect(settings.database_path)
        tables = {
            row[0] for row in inspector.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        inspector.close()
        assert "site_links" not in tables
        assert "is_admin" not in {
            row[1]
            for row in sqlite3.connect(settings.database_path).execute("PRAGMA table_info(users)")
        }
    engine.dispose()
    assert file_digest(legacy / "app.db") == old_database_hash
    assert old_files == sorted(
        (path.relative_to(legacy).as_posix(), file_digest(path))
        for path in legacy.rglob("*")
        if path.is_file()
    )


def test_dry_run_does_not_create_new_database(tmp_path: Path) -> None:
    legacy = generate_v1_data(tmp_path / "legacy")
    settings = Settings(data_dir=tmp_path / "dry-run-output")
    report = migrate_legacy(settings, legacy, dry_run=True)
    assert report.status == "dry-run"
    assert not settings.database_path.exists()
    assert report.discarded_site_links["count"] == 1


def test_startup_auto_migrates_and_serves_legacy_site(tmp_path: Path) -> None:
    data = generate_v1_data(tmp_path / "auto-data")
    settings = Settings(data_dir=data, auto_migrate=True)
    with TestClient(create_app(settings)) as client:
        assert settings.database_path.is_file()
        assert client.get("/api/v1/setup/status").json() == {"required": False}
        response = client.get("/sites/alpha/")
        assert response.status_code == 200
        assert "alpha two" in response.text


def test_failed_auto_migration_refuses_startup_and_keeps_report(tmp_path: Path) -> None:
    data = generate_v1_data(tmp_path / "broken-data")
    (data / "sites" / "alpha" / "releases" / "2" / "index.html").unlink()
    settings = Settings(data_dir=data, auto_migrate=True)
    with pytest.raises(MigrationError), TestClient(create_app(settings)):
        pass
    assert not settings.database_path.exists()
    reports = list(data.glob("migration-report-*.json"))
    assert len(reports) == 1
    assert '"status": "failed"' in reports[0].read_text(encoding="utf-8")
