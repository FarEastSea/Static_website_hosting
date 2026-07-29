"""API integration tests for user management."""

class TestUsers:
    def test_list_users(self, admin_client):
        resp = admin_client.get("/api/users")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) >= 1
        assert data[0]["username"] == "admin"

    def test_list_requires_auth(self, client):
        resp = client.get("/api/users")
        assert resp.status_code == 401

    def test_create_user(self, admin_client):
        resp = admin_client.post("/api/users", json={
            "username": "editor1",
            "password": "test123456",
            "role": "admin",
        })
        assert resp.status_code == 201
        assert resp.json()["username"] == "editor1"

    def test_create_duplicate_username(self, admin_client):
        admin_client.post("/api/users", json={"username": "dup", "password": "test123456"})
        resp = admin_client.post("/api/users", json={"username": "dup", "password": "test123456"})
        assert resp.status_code == 409

    def test_toggle_user_active(self, admin_client):
        resp = admin_client.post("/api/users", json={
            "username": "tog", "password": "test123456",
        })
        uid = resp.json()["id"]
        resp = admin_client.patch(f"/api/users/{uid}", json={"is_active": False})
        assert resp.status_code == 200
        assert resp.json()["is_active"] is False

    def test_cannot_disable_last_admin(self, admin_client):
        admin_id = admin_client.get("/api/users").json()[0]["id"]
        resp = admin_client.patch(f"/api/users/{admin_id}", json={"is_active": False})
        assert resp.status_code == 400

    def test_cannot_delete_self(self, admin_client):
        admin_user = admin_client.get("/api/users")
        admin_id = admin_user.json()[0]["id"]
        resp = admin_client.delete(f"/api/users/{admin_id}")
        assert resp.status_code == 400

    def test_cannot_delete_last_admin(self, admin_client):
        admin_id = admin_client.get("/api/users").json()[0]["id"]
        resp = admin_client.delete(f"/api/users/{admin_id}")
        assert resp.status_code == 400

    def test_reset_password(self, admin_client):
        resp = admin_client.post("/api/users", json={
            "username": "pwuser", "password": "test123456",
        })
        uid = resp.json()["id"]
        resp = admin_client.patch(f"/api/users/{uid}", json={"password": "newpassword123"})
        assert resp.status_code == 200
