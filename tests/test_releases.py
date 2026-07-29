"""API integration tests for release management."""

import zipfile

import pytest


@pytest.fixture(autouse=True)
def _create_site(admin_client, sample_zip):
    with open(sample_zip, "rb") as f:
        admin_client.post(
            "/api/sites",
            data={"name": "Rel Site", "slug": "rel"},
            files={"file": ("site.zip", f, "application/zip")},
        )


class TestReleases:
    def test_list_releases(self, admin_client):
        resp = admin_client.get("/api/sites/rel/releases")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) >= 1
        assert data[0]["status"] == "active"
        assert data[0]["version"] == 1

    def test_replace_creates_new_release(self, admin_client, tmp_path):
        zip2 = tmp_path / "v2.zip"
        with zipfile.ZipFile(zip2, "w") as zf:
            zf.writestr("index.html", "<html><body>V2</body></html>")
        with open(zip2, "rb") as f:
            resp = admin_client.post(
                "/api/sites/rel/replace",
                data={"mode": "incremental"},
                files={"file": ("v2.zip", f, "application/zip")},
            )
        assert resp.status_code == 200

        releases = admin_client.get("/api/sites/rel/releases").json()
        assert len(releases) == 2
        # List is ORDER BY version DESC: v2 (active) first, v1 (inactive) second
        assert releases[0]["version"] == 2
        assert releases[0]["status"] == "active"
        assert releases[1]["version"] == 1
        assert releases[1]["status"] == "inactive"

    def test_rollback_via_activate(self, admin_client, tmp_path):
        zip2 = tmp_path / "v2.zip"
        with zipfile.ZipFile(zip2, "w") as zf:
            zf.writestr("index.html", "<html><body>V2</body></html>")
        with open(zip2, "rb") as f:
            admin_client.post(
                "/api/sites/rel/replace",
                data={"mode": "incremental"},
                files={"file": ("v2.zip", f, "application/zip")},
            )

        releases = admin_client.get("/api/sites/rel/releases").json()
        # v2 is at index 0 (DESC order), v1 at index 1
        release_id = releases[1]["id"]

        resp = admin_client.post(f"/api/sites/rel/releases/{release_id}/activate")
        assert resp.status_code == 200, resp.text
        assert resp.json()["status"] == "active"
        assert resp.json()["version"] == 1

    def test_delete_inactive_release(self, admin_client, tmp_path):
        zip2 = tmp_path / "v2.zip"
        with zipfile.ZipFile(zip2, "w") as zf:
            zf.writestr("index.html", "<html><body>V2</body></html>")
        with open(zip2, "rb") as f:
            admin_client.post(
                "/api/sites/rel/replace",
                data={"mode": "incremental"},
                files={"file": ("v2.zip", f, "application/zip")},
            )

        releases = admin_client.get("/api/sites/rel/releases").json()
        # v2 is at index 0 (DESC order), v1 at index 1
        release_id = releases[1]["id"]

        resp = admin_client.delete(f"/api/sites/rel/releases/{release_id}")
        assert resp.status_code == 200

        releases = admin_client.get("/api/sites/rel/releases").json()
        assert len(releases) == 1

    def test_cannot_delete_active_release(self, admin_client):
        releases = admin_client.get("/api/sites/rel/releases").json()
        release_id = releases[0]["id"]
        resp = admin_client.delete(f"/api/sites/rel/releases/{release_id}")
        assert resp.status_code == 400
