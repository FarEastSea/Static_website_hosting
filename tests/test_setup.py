from app.database import db_session


def test_setup_status_when_no_users(client):
    with db_session() as db:
        db.execute("DELETE FROM users")
    response = client.get("/api/setup/status")
    assert response.status_code == 200
    assert response.json() == {"required": True}


def test_setup_creates_first_admin_and_logs_in(client):
    with db_session() as db:
        db.execute("DELETE FROM users")
    response = client.post(
        "/api/setup", json={"username": "owner", "password": "strong-password"}
    )
    assert response.status_code == 201
    assert response.json() == {"username": "owner"}
    assert client.get("/api/auth/me").json()["username"] == "owner"


def test_setup_cannot_run_twice(client):
    response = client.post(
        "/api/setup", json={"username": "owner", "password": "strong-password"}
    )
    assert response.status_code == 409


def test_setup_requires_strong_enough_password(client):
    with db_session() as db:
        db.execute("DELETE FROM users")
    response = client.post("/api/setup", json={"username": "owner", "password": "short"})
    assert response.status_code == 422
