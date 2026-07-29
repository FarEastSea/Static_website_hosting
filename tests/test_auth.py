"""API integration tests for authentication."""
# See: relevant endpoint app/api/auth.py


from app import config
from app.auth import (
    create_session_token,
    hash_password,
    parse_session_token,
    verify_password,
)
from app.database import db_session


class TestPasswordHashing:
    def test_hash_and_verify(self):
        pw, salt = hash_password("test-password")
        assert len(pw) > 0
        assert len(salt) > 0
        assert verify_password("test-password", pw, salt)

    def test_wrong_password_fails(self):
        pw, salt = hash_password("correct")
        assert not verify_password("wrong", pw, salt)

    def test_different_salts(self):
        pw1, _salt1 = hash_password("same")
        pw2, _salt2 = hash_password("same")
        assert pw1 != pw2  # different salts → different hashes


class TestSessionToken:
    def test_create_and_parse(self):
        token = create_session_token(1, "admin")
        parsed = parse_session_token(token)
        assert parsed is not None
        assert parsed["id"] == 1
        assert parsed["username"] == "admin"

    def test_invalid_token(self):
        assert parse_session_token("invalid") is None
        assert parse_session_token("") is None
        assert parse_session_token(None) is None

    def test_tampered_token(self):
        token = create_session_token(1, "admin")
        # Modify a character
        tampered = "x" + token[1:]
        assert parse_session_token(tampered) is None


class TestLogin:
    def test_success(self, client):
        resp = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["username"] == "admin"
        assert "ssm_session" in resp.cookies

    def test_wrong_password(self, client):
        resp = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
        assert resp.status_code == 401

    def test_unknown_user(self, client):
        resp = client.post("/api/auth/login", json={"username": "nobody", "password": "x"})
        assert resp.status_code == 401

    def test_me_endpoint(self, admin_client):
        resp = admin_client.get("/api/auth/me")
        assert resp.status_code == 200
        data = resp.json()
        assert data["username"] == "admin"
        assert data["role"] == "admin"

    def test_me_without_auth(self, client):
        resp = client.get("/api/auth/me")
        assert resp.status_code == 401

    def test_logout(self, admin_client):
        resp = admin_client.post("/api/auth/logout")
        assert resp.status_code == 200
        resp2 = admin_client.get("/api/auth/me")
        assert resp2.status_code == 401


class TestRateLimiting:
    def test_rate_limit_exceeded(self, client):
        """Rate limiter should block after too many attempts."""
        original = config.LOGIN_RATE_LIMIT
        config.LOGIN_RATE_LIMIT = 2
        try:
            resp = client.post("/api/auth/login", json={"username": "ratelimit", "password": "wrong"})
            assert resp.status_code == 401
            resp = client.post("/api/auth/login", json={"username": "ratelimit", "password": "wrong"})
            assert resp.status_code == 401
            resp = client.post("/api/auth/login", json={"username": "ratelimit", "password": "wrong"})
            assert resp.status_code == 429
            assert "rate" in resp.text.lower() or "attempt" in resp.text.lower()
        finally:
            config.LOGIN_RATE_LIMIT = original


class TestAuditLogging:
    def test_login_creates_audit_entry(self, admin_client):
        with db_session() as db:
            count = db.execute(
                "SELECT COUNT(*) FROM audit_logs WHERE action = 'login.success'"
            ).fetchone()[0]
        assert count >= 1
