from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.core.config import Settings, get_settings
from atlas.db.base import utcnow
from atlas.main import create_app
from atlas.models import RecycleItem
from tests.conftest import zip_upload


def test_user_management_and_last_admin_guard(client: TestClient, admin: dict[str, object]) -> None:
    admin_id = admin["id"]
    assert client.patch(f"/api/v1/users/{admin_id}", json={"is_active": False}).status_code == 409
    assert client.delete(f"/api/v1/users/{admin_id}").status_code == 409
    created = client.post(
        "/api/v1/users",
        json={
            "username": "operator",
            "display_name": "运维",
            "password": "operator-pass",
            "role": "admin",
        },
    )
    assert created.status_code == 201
    operator_id = created.json()["id"]
    weak = client.post(f"/api/v1/users/{operator_id}/password", json={"password": "too-short"})
    assert weak.status_code == 422
    changed = client.post(
        f"/api/v1/users/{operator_id}/password", json={"password": "new-password"}
    )
    assert changed.status_code == 204
    assert client.patch(f"/api/v1/users/{admin_id}", json={"role": "editor"}).status_code == 200
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"username": "operator", "password": "new-password"},
        ).status_code
        == 200
    )
    assert client.delete(f"/api/v1/users/{operator_id}").status_code == 409


def test_audit_filter_and_health(client: TestClient, published_site: dict[str, object]) -> None:
    live = client.get("/api/v1/health/live")
    ready = client.get("/api/v1/health/ready")
    assert live.json() == {"status": "ok"}
    assert ready.json() == {"status": "ok"}
    audit = client.get("/api/v1/audit", params={"action": "release.publish"})
    assert audit.status_code == 200
    assert audit.json()["total"] == 1
    assert audit.json()["items"][0]["details_json"]["site"] == "demo-site"


def test_editor_can_update_own_profile_and_password(
    client: TestClient, admin: dict[str, object]
) -> None:
    created = client.post(
        "/api/v1/users",
        json={
            "username": "editor",
            "display_name": "编辑者",
            "password": "editor-passwd",
            "role": "editor",
        },
    ).json()
    client.post("/api/v1/auth/logout")
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"username": "editor", "password": "editor-passwd"},
        ).status_code
        == 200
    )
    assert (
        client.patch(f"/api/v1/users/{created['id']}", json={"display_name": "新名称"}).status_code
        == 200
    )
    assert (
        client.patch(f"/api/v1/users/{admin['id']}", json={"display_name": "越权"}).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/users/{created['id']}/password",
            json={"password": "editor-new-pass"},
        ).status_code
        == 204
    )


def test_host_isolation_and_admin_redirect(tmp_path: Path) -> None:
    settings = Settings(
        data_dir=tmp_path / "host-data",
        admin_hosts=["admin.example.test"],
        sites_hosts=["sites.example.test"],
    )
    with TestClient(create_app(settings)) as client:
        site_headers = {"host": "sites.example.test"}
        assert client.get("/api/v1/health/live", headers=site_headers).status_code == 200
        assert client.get("/api/v1/sites", headers=site_headers).status_code == 404
        assert client.get("/", headers=site_headers).status_code == 404
        response = client.get(
            "/sites/demo-site/", headers={"host": "admin.example.test"}, follow_redirects=False
        )
        assert response.status_code == 302
        assert response.headers["location"] == "http://sites.example.test/sites/demo-site/"


def test_expired_recycle_cleanup(client: TestClient, published_site: dict[str, object]) -> None:
    client.delete("/api/v1/sites/demo-site")
    with client.app.state.session_factory.begin() as db:
        item = db.scalar(select(RecycleItem))
        assert item is not None
        item.purge_after = utcnow() - timedelta(seconds=1)
    with client.app.state.session_factory.begin() as db:
        assert client.app.state.recycle_service.purge_expired(db) == 1
    assert client.get("/api/v1/recycle").json() == []


def test_release_limit_prunes_old_non_active(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "prune-data", max_releases_per_site=2)
    with TestClient(create_app(settings)) as client:
        client.post(
            "/api/v1/setup",
            json={"username": "admin", "display_name": "管理员", "password": "correct-horse"},
        )
        client.post("/api/v1/auth/login", json={"username": "admin", "password": "correct-horse"})
        client.post("/api/v1/sites", json={"slug": "prune-site", "name": "剪枝"})
        ids = []
        for version in range(2):
            response = client.post(
                "/api/v1/sites/prune-site/releases",
                files={"file": ("index.html", f"v{version}".encode(), "text/html")},
            )
            assert response.status_code == 201, response.text
            ids.append(response.json()["id"])
        rejected = client.post(
            "/api/v1/sites/prune-site/releases",
            files={
                "file": (
                    "missing-entry.zip",
                    zip_upload({"readme.txt": "invalid"}),
                    "application/zip",
                )
            },
        )
        assert rejected.status_code == 400
        assert [
            item["version"] for item in client.get("/api/v1/sites/prune-site/releases").json()
        ] == [2, 1]
        third = client.post(
            "/api/v1/sites/prune-site/releases",
            files={"file": ("index.html", b"v2", "text/html")},
        )
        assert third.status_code == 201
        releases = client.get("/api/v1/sites/prune-site/releases").json()
        assert [item["version"] for item in releases] == [3, 2]
        assert client.get(f"/api/v1/releases/{ids[0]}").status_code == 404


def test_comma_separated_hosts_and_legacy_environment(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("ATLAS_ADMIN_HOSTS", "admin.example.test,ops.example.test")
    monkeypatch.setenv("SSM_SITES_HOSTS", "sites.example.test")
    monkeypatch.setenv("SSM_DATA_DIR", str(tmp_path / "legacy-env-data"))
    settings = get_settings()
    assert settings.admin_hosts == ["admin.example.test", "ops.example.test"]
    assert settings.sites_hosts == ["sites.example.test"]
    assert settings.data_dir == (tmp_path / "legacy-env-data").resolve()
