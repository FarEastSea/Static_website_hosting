"""API integration tests for site CRUD, replace, releases, links."""

import zipfile

import pytest


class TestSitesList:
    def test_list_empty(self, admin_client):
        resp = admin_client.get("/api/sites")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_list_requires_auth(self, client):
        resp = client.get("/api/sites")
        assert resp.status_code == 401


class TestSiteUpload:
    def test_upload_zip(self, admin_client, sample_zip):
        with open(sample_zip, "rb") as f:
            resp = admin_client.post(
                "/api/sites",
                data={"name": "Test Site", "slug": "test-site", "description": "A test"},
                files={"file": ("site.zip", f, "application/zip")},
            )
        assert resp.status_code == 201, resp.text
        data = resp.json()
        assert data["slug"] == "test-site"
        assert data["name"] == "Test Site"
        assert data["is_active"] is True

    def test_upload_duplicate_slug(self, admin_client, sample_zip):
        with open(sample_zip, "rb") as f:
            admin_client.post(
                "/api/sites",
                data={"name": "First", "slug": "dup"},
                files={"file": ("site.zip", f, "application/zip")},
            )
        with open(sample_zip, "rb") as f:
            resp = admin_client.post(
                "/api/sites",
                data={"name": "Second", "slug": "dup"},
                files={"file": ("site.zip", f, "application/zip")},
            )
        assert resp.status_code == 409

    def test_upload_single_html(self, admin_client, sample_html):
        with open(sample_html, "rb") as f:
            resp = admin_client.post(
                "/api/sites",
                data={"name": "HTML Page", "slug": "html-page"},
                files={"file": ("page.html", f, "text/html")},
            )
        assert resp.status_code == 201, resp.text

    def test_upload_requires_auth(self, client, sample_zip):
        with open(sample_zip, "rb") as f:
            resp = client.post(
                "/api/sites",
                data={"name": "X", "slug": "x"},
                files={"file": ("site.zip", f, "application/zip")},
            )
        assert resp.status_code == 401


class TestSiteUpdate:
    @pytest.fixture(autouse=True)
    def _create_site(self, admin_client, sample_zip):
        with open(sample_zip, "rb") as f:
            resp = admin_client.post(
                "/api/sites",
                data={"name": "Original", "slug": "upd"},
                files={"file": ("site.zip", f, "application/zip")},
            )
        assert resp.status_code == 201

    def test_update_name(self, admin_client):
        resp = admin_client.patch("/api/sites/upd", json={"name": "Updated Name"})
        assert resp.status_code == 200
        assert resp.json()["name"] == "Updated Name"

    def test_toggle_active(self, admin_client):
        resp = admin_client.patch("/api/sites/upd", json={"is_active": False})
        assert resp.status_code == 200
        assert resp.json()["is_active"] is False


class TestSiteDelete:
    @pytest.fixture(autouse=True)
    def _create_site(self, admin_client, sample_zip):
        with open(sample_zip, "rb") as f:
            admin_client.post(
                "/api/sites",
                data={"name": "Delete Me", "slug": "del"},
                files={"file": ("site.zip", f, "application/zip")},
            )

    def test_soft_delete(self, admin_client):
        resp = admin_client.delete("/api/sites/del")
        assert resp.status_code == 200
        resp = admin_client.get("/api/sites")
        slugs = [s["slug"] for s in resp.json()]
        assert "del" not in slugs


class TestSiteReplace:
    @pytest.fixture(autouse=True)
    def _create_site(self, admin_client, sample_zip):
        with open(sample_zip, "rb") as f:
            admin_client.post(
                "/api/sites",
                data={"name": "Replace Me", "slug": "rep"},
                files={"file": ("site.zip", f, "application/zip")},
            )

    def test_replace_incremental(self, admin_client, tmp_path):
        zip2 = tmp_path / "v2.zip"
        with zipfile.ZipFile(zip2, "w") as zf:
            zf.writestr("index.html", "<html><body>V2</body></html>")
        with open(zip2, "rb") as f:
            resp = admin_client.post(
                "/api/sites/rep/replace",
                data={"mode": "incremental"},
                files={"file": ("v2.zip", f, "application/zip")},
            )
        assert resp.status_code == 200, resp.text


class TestSiteLinks:
    @pytest.fixture(autouse=True)
    def _create_sites(self, admin_client, sample_zip):
        with open(sample_zip, "rb") as f:
            admin_client.post("/api/sites", data={"name": "A", "slug": "site-a"}, files={"file": ("a.zip", f, "application/zip")})
            admin_client.post("/api/sites", data={"name": "B", "slug": "site-b"}, files={"file": ("b.zip", f, "application/zip")})

    def test_create_link(self, admin_client):
        resp = admin_client.post("/api/sites/site-a/links", json={"target_slug": "site-b", "relation": "related"})
        assert resp.status_code == 200

    def test_self_link_rejected(self, admin_client):
        resp = admin_client.post("/api/sites/site-a/links", json={"target_slug": "site-a"})
        assert resp.status_code == 400

    def test_delete_link(self, admin_client):
        admin_client.post("/api/sites/site-a/links", json={"target_slug": "site-b"})
        resp = admin_client.delete("/api/sites/site-a/links/site-b")
        assert resp.status_code == 200
