"""Pytest configuration and fixtures for Static Site Manager API tests."""

import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Set test environment BEFORE importing app modules
os.environ["SSM_ENV"] = "development"
os.environ["SSM_DATA_DIR"] = tempfile.mkdtemp(prefix="ssm-test-")
os.environ["SSM_SESSION_SECRET"] = "test-secret-not-for-production"
os.environ["SSM_ADMIN_USERNAME"] = "admin"
os.environ["SSM_ADMIN_PASSWORD"] = "admin123"
os.environ["SSM_ADMIN_HOSTS"] = "testadmin.example.com"
os.environ["SSM_SITES_HOSTS"] = "testsites.example.com"
os.environ["SSM_LOGIN_RATE_LIMIT"] = "100"

from app.database import db_session, init_db
from app.main import app


@pytest.fixture(autouse=True)
def _reset_database():
    """Create a fresh database and clean filesystem for each test."""
    init_db()
    yield
    import shutil

    from app import config

    data_dir = config.DATA_DIR
    for sub in ("sites", "locks", "recycle_bin"):
        path = data_dir / sub
        if path.exists():
            shutil.rmtree(path, ignore_errors=True)

    with db_session() as db:
        db.execute("DELETE FROM audit_logs")
        db.execute("DELETE FROM site_releases")
        db.execute("DELETE FROM site_links")
        db.execute("DELETE FROM sites")
        db.execute("DELETE FROM users WHERE username != 'admin'")
        from app.auth import hash_password
        pw, salt = hash_password("admin123")
        db.execute(
            "UPDATE users SET password_hash = ?, salt = ? WHERE username = 'admin'",
            (pw, salt),
        )


@pytest.fixture
def client():
    """FastAPI TestClient with default headers."""
    with TestClient(app) as c:
        yield c


@pytest.fixture
def admin_client(client):
    """TestClient pre-authenticated as admin via cookie jar."""
    resp = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    assert resp.status_code == 200, f"Login failed: {resp.text}"
    return client


@pytest.fixture
def sample_zip(tmp_path) -> Path:
    """Create a minimal valid site ZIP."""
    import zipfile

    zip_path = tmp_path / "test-site.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("index.html", "<html><body>Hello</body></html>")
        zf.writestr("style.css", "body { color: red; }")
    return zip_path


@pytest.fixture
def sample_html(tmp_path) -> Path:
    """Create a single HTML file upload."""
    html_path = tmp_path / "page.html"
    html_path.write_text("<html><body>Single page</body></html>")
    return html_path


@pytest.fixture
def malicious_zip(tmp_path) -> Path:
    """ZIP with path traversal attempt."""
    import zipfile

    zip_path = tmp_path / "malicious.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("../../etc/passwd", "root:x:0:0:root")
    return zip_path
