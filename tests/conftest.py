from __future__ import annotations

import io
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from atlas.core.config import Settings
from atlas.main import create_app


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        data_dir=tmp_path / "data",
        max_upload_bytes=1024 * 1024,
        max_unzipped_bytes=2 * 1024 * 1024,
        max_files_per_site=50,
        max_releases_per_site=3,
        login_rate_limit=3,
        recycle_retention_days=7,
    )


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as value:
        yield value


@pytest.fixture
def admin(client: TestClient) -> dict[str, Any]:
    response = client.post(
        "/api/v1/setup",
        json={"username": "admin", "display_name": "管理员", "password": "correct-horse"},
    )
    assert response.status_code == 201, response.text
    login = client.post(
        "/api/v1/auth/login", json={"username": "admin", "password": "correct-horse"}
    )
    assert login.status_code == 200, login.text
    return login.json()


def zip_upload(files: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


@pytest.fixture
def published_site(client: TestClient, admin: dict[str, Any]) -> dict[str, Any]:
    site = client.post(
        "/api/v1/sites",
        json={"slug": "demo-site", "name": "演示站点", "not_found_mode": "404"},
    )
    assert site.status_code == 201, site.text
    release = client.post(
        "/api/v1/sites/demo-site/releases",
        files={"file": ("index.html", b"<h1>Atlas v1</h1>", "text/html")},
        data={"description": "首个版本"},
    )
    assert release.status_code == 201, release.text
    return {"site": site.json(), "release": release.json()}
