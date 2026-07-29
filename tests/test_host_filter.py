"""Tests for the host-based domain isolation middleware."""


class TestHostFilter:
    """Simulate requests coming through different domains."""

    def test_admin_domain_allows_admin_routes(self, admin_client):
        admin_client.headers["Host"] = "testadmin.example.com"
        resp = admin_client.get("/api/sites")
        assert resp.status_code == 200

    def test_sites_domain_blocks_admin_routes(self, admin_client):
        admin_client.headers["Host"] = "testsites.example.com"
        resp = admin_client.get("/api/sites")
        assert resp.status_code == 404

    def test_sites_domain_blocks_auth_routes(self, admin_client):
        admin_client.headers["Host"] = "testsites.example.com"
        resp = admin_client.get("/api/auth/me")
        assert resp.status_code == 404

    def test_sites_domain_allows_site_files(self, admin_client, sample_zip):
        admin_client.headers["Host"] = "testadmin.example.com"
        with open(sample_zip, "rb") as f:
            admin_client.post(
                "/api/sites",
                data={"name": "Host Test", "slug": "host-test"},
                files={"file": ("site.zip", f, "application/zip")},
            )
        admin_client.headers["Host"] = "testsites.example.com"
        resp = admin_client.get("/sites/host-test/")
        assert resp.status_code in (200, 302, 307)

    def test_sites_domain_allows_runtime(self, admin_client, sample_zip):
        admin_client.headers["Host"] = "testadmin.example.com"
        with open(sample_zip, "rb") as f:
            admin_client.post(
                "/api/sites",
                data={"name": "Runtime Test", "slug": "rt-test"},
                files={"file": ("site.zip", f, "application/zip")},
            )
        admin_client.headers["Host"] = "testsites.example.com"
        resp = admin_client.get("/api/runtime/rt-test.json")
        assert resp.status_code == 200

    def test_sites_domain_blocks_admin_page(self, admin_client):
        admin_client.headers["Host"] = "testsites.example.com"
        resp = admin_client.get("/admin")
        assert resp.status_code == 404

    def test_no_host_config_allows_all(self, admin_client):
        import app.config as cfg
        original_admin = cfg.SSM_ADMIN_HOSTS
        original_sites = cfg.SSM_SITES_HOSTS
        cfg.SSM_ADMIN_HOSTS = []
        cfg.SSM_SITES_HOSTS = []
        try:
            admin_client.headers["Host"] = "anydomain.com"
            resp = admin_client.get("/api/sites")
            assert resp.status_code == 200
        finally:
            cfg.SSM_ADMIN_HOSTS = original_admin
            cfg.SSM_SITES_HOSTS = original_sites
