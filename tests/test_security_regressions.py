import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from atlas.core.config import Settings
from atlas.core.errors import AtlasError
from atlas.db.session import get_session
from atlas.main import create_app
from atlas.services.storage import StorageService, resolve_within, safe_relative_path
from tests.conftest import zip_upload


@pytest.mark.parametrize("trusted", [False, True])
def test_forwarded_host_and_scheme(tmp_path, trusted):
    settings = Settings(
        data_dir=tmp_path,
        admin_hosts=["admin.test"],
        sites_hosts=["sites.test"],
        trust_forwarded_host=trusted,
    )
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/v1/sites", headers={"host": "evil.test"}).status_code == 404
        assert client.get("/api/v1/health/live", headers={"host": "evil.test"}).status_code == 200
        response = client.get(
            "/api/v1/sites", headers={"host": "sites.test", "x-forwarded-host": "admin.test"}
        )
        assert response.status_code == (401 if trusted else 404)
        response = client.get(
            "/sites/demo/",
            headers={"host": "admin.test", "x-forwarded-proto": "https"},
            follow_redirects=False,
        )
        assert (
            response.headers["location"]
            == ("https" if trusted else "http") + "://sites.test/sites/demo/"
        )


@pytest.mark.parametrize("endpoint", ["sites", "audit"])
@pytest.mark.parametrize("query", ["page=0", "page_size=-1", "page_size=101"])
def test_invalid_pagination(client, admin, endpoint, query):
    assert client.get(f"/api/v1/{endpoint}?{query}").status_code == 422


@pytest.mark.parametrize("name", ["C:/escape.txt", "assets/C:escape.txt", "../escape.txt"])
def test_zip_unsafe_paths(client, published_site, name):
    response = client.post(
        "/api/v1/sites/demo-site/releases",
        files={
            "file": ("unsafe.zip", zip_upload({"index.html": "ok", name: "bad"}), "application/zip")
        },
    )
    assert response.status_code == 400


def test_colon_filename_platform_rules(tmp_path):
    if os.name == "nt":
        with pytest.raises(AtlasError):
            safe_relative_path("assets/notes:2026.css")
    else:
        assert str(safe_relative_path("assets/notes:2026.css")) == "assets/notes:2026.css"
    with pytest.raises(AtlasError):
        resolve_within(tmp_path, Path("../escape"))


def test_overview_and_release_summaries(client, published_site):
    assert client.post("/api/v1/sites", json={"slug": "empty", "name": "Empty"}).status_code == 201
    listed = client.get("/api/v1/sites/demo-site/releases").json()
    assert "manifest_json" not in listed[0]
    release_id = listed[0]["id"]
    assert client.get(f"/api/v1/releases/{release_id}").json()["manifest_json"]
    assert client.get(f"/api/v1/releases/{release_id}/files").json()["files"]
    sites = client.get("/api/v1/sites?sort=size").json()["items"]
    assert [site["slug"] for site in sites] == ["demo-site", "empty"]
    overview = client.get("/api/v1/overview").json()
    assert overview["site_count"] == 2
    assert overview["release_count"] == 1
    assert overview["total_size"] == sum(site["total_size"] for site in sites)
    assert overview["recent_release_dates"][0].endswith("Z")
    assert len(overview["recent_audit"]) <= 8
    client.delete("/api/v1/sites/demo-site")
    overview = client.get("/api/v1/overview").json()
    assert overview["site_count"] == 1
    assert overview["release_count"] == overview["total_size"] == 0
    assert overview["recent_release_dates"] == []


def test_overview_requires_login(client):
    assert client.get("/api/v1/overview").status_code == 401


def test_ready_storage_failure(client, settings):
    settings.storage_dir = settings.data_dir / "missing"
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "degraded"}


def test_ready_database_failure(client):
    class BrokenSession:
        def execute(self, statement):
            raise OperationalError("SELECT 1", {}, Exception("unavailable"))

    client.app.dependency_overrides[get_session] = lambda: BrokenSession()
    try:
        assert client.get("/api/v1/health/ready").status_code == 503
    finally:
        client.app.dependency_overrides.clear()


def test_lock_exclusion_and_orphan_file(settings):
    settings.ensure_directories()
    storage = StorageService(settings)
    lock = settings.locks_dir / "demo.lock"
    lock.write_text("old process")
    os.utime(lock, (1, 1))
    with (
        storage.site_lock("demo"),
        pytest.raises(AtlasError),
        StorageService(settings).site_lock("demo", timeout=0.01),
    ):
        pytest.fail("active lock was stolen")
    with storage.site_lock("demo", timeout=0.01):
        pass


def test_process_exit_releases_lock(settings):
    settings.ensure_directories()
    script = """import sys,time
from pathlib import Path
from atlas.core.config import Settings
from atlas.services.storage import StorageService
with StorageService(Settings(data_dir=Path(sys.argv[1]))).site_lock('process'):
    print('locked', flush=True)
    time.sleep(30)
"""
    process = subprocess.Popen(
        [sys.executable, "-c", script, str(settings.data_dir)], stdout=subprocess.PIPE, text=True
    )
    try:
        assert process.stdout.readline().strip() == "locked"
        with pytest.raises(AtlasError), StorageService(settings).site_lock("process", timeout=0.01):
            pytest.fail("other process owns the lock")
    finally:
        process.terminate()
        process.wait(timeout=5)
    with StorageService(settings).site_lock("process", timeout=0.1):
        pass
