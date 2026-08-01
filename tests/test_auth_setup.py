from __future__ import annotations

import base64
import hashlib

from fastapi.testclient import TestClient
from sqlalchemy import select

from atlas.core.security import PBKDF2
from atlas.models import User


def test_setup_login_and_server_sessions(client: TestClient) -> None:
    assert client.get("/api/v1/setup/status").json() == {"required": True}
    weak = client.post(
        "/api/v1/setup",
        json={"username": "admin", "display_name": "管理员", "password": "short"},
    )
    assert weak.status_code == 422
    created = client.post(
        "/api/v1/setup",
        json={"username": "admin", "display_name": "管理员", "password": "correct-horse"},
    )
    assert created.status_code == 201
    assert "password_hash" not in created.json()
    assert client.get("/api/v1/setup/status").json() == {"required": False}
    assert (
        client.post(
            "/api/v1/setup",
            json={"username": "second", "display_name": "重复", "password": "correct-horse"},
        ).status_code
        == 409
    )

    login = client.post(
        "/api/v1/auth/login", json={"username": "admin", "password": "correct-horse"}
    )
    assert login.status_code == 200
    assert login.cookies.get("atlas_session")
    assert client.get("/api/v1/auth/me").json()["username"] == "admin"
    sessions = client.get("/api/v1/auth/sessions")
    assert sessions.status_code == 200
    assert len(sessions.json()) == 1
    assert client.delete("/api/v1/auth/sessions").json() == {"revoked": 1}
    assert client.get("/api/v1/auth/me").status_code == 401


def test_login_rate_limit_is_persisted(client: TestClient, admin: dict[str, object]) -> None:
    client.post("/api/v1/auth/logout")
    statuses = []
    for _ in range(3):
        response = client.post(
            "/api/v1/auth/login", json={"username": "admin", "password": "wrong-password"}
        )
        statuses.append(response.status_code)
    assert statuses == [401, 401, 429]
    blocked = client.post(
        "/api/v1/auth/login", json={"username": "admin", "password": "correct-horse"}
    )
    assert blocked.status_code == 429


def test_legacy_password_is_upgraded_after_login(client: TestClient) -> None:
    password = "legacy-passwd"
    salt = base64.urlsafe_b64encode(b"0123456789abcdef").decode()
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000)
    encoded = base64.urlsafe_b64encode(digest).decode()
    with client.app.state.session_factory.begin() as db:
        db.add(
            User(
                username="legacy",
                display_name="旧用户",
                password_hash=f"{salt}${encoded}",
                password_algo=PBKDF2,
                role="admin",
            )
        )
    response = client.post("/api/v1/auth/login", json={"username": "legacy", "password": password})
    assert response.status_code == 200
    with client.app.state.session_factory() as db:
        user = db.scalar(select(User).where(User.username == "legacy"))
        assert user is not None
        assert user.password_algo == "argon2id"
        assert user.password_hash.startswith("$argon2id$")
