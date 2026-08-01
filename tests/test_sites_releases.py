from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import zip_upload


def test_site_crud_publish_public_urls_and_runtime(
    client: TestClient, published_site: dict[str, object]
) -> None:
    listing = client.get("/api/v1/sites")
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    site = client.get("/api/v1/sites/demo-site").json()
    assert site["active_release_id"] == published_site["release"]["id"]  # type: ignore[index]
    updated = client.patch(
        "/api/v1/sites/demo-site", json={"description": "新版说明", "not_found_mode": "spa"}
    )
    assert updated.status_code == 200
    assert updated.json()["description"] == "新版说明"

    public = client.get("/sites/demo-site/")
    assert public.status_code == 200
    assert "Atlas v1" in public.text
    assert "sandbox" in public.headers["content-security-policy"]
    assert client.get("/sites/demo-site/missing/route").status_code == 200
    runtime = client.get("/api/runtime/demo-site.json").json()
    assert runtime["site"]["slug"] == "demo-site"
    assert runtime["links"] == []
    assert runtime["features"]["site_links"] is False
    redirect = client.get("/sites/demo-site", follow_redirects=False)
    assert redirect.status_code == 308


def test_release_timeline_activate_delete_and_manifest(
    client: TestClient, published_site: dict[str, object]
) -> None:
    second = client.post(
        "/api/v1/sites/demo-site/releases",
        files={
            "file": (
                "site.zip",
                zip_upload({"bundle/index.html": "version two", "bundle/app.js": "ok"}),
                "application/zip",
            )
        },
        data={"description": "第二版"},
    )
    assert second.status_code == 201, second.text
    first_id = published_site["release"]["id"]  # type: ignore[index]
    second_id = second.json()["id"]
    files = client.get(f"/api/v1/releases/{second_id}/files").json()["files"]
    assert [item["path"] for item in files] == ["app.js", "index.html"]
    assert client.post(f"/api/v1/releases/{first_id}/activate").status_code == 200
    assert "Atlas v1" in client.get("/sites/demo-site/").text
    assert client.delete(f"/api/v1/releases/{first_id}").status_code == 409
    assert client.delete(f"/api/v1/releases/{second_id}").status_code == 204


def test_upload_security_rejects_traversal_and_missing_entry(
    client: TestClient, published_site: dict[str, object]
) -> None:
    traversal = client.post(
        "/api/v1/sites/demo-site/releases",
        files={"file": ("evil.zip", zip_upload({"../index.html": "bad"}), "application/zip")},
    )
    assert traversal.status_code == 400
    missing = client.post(
        "/api/v1/sites/demo-site/releases",
        files={"file": ("bad.zip", zip_upload({"hello.txt": "bad"}), "application/zip")},
    )
    assert missing.status_code == 400
    unsupported = client.post(
        "/api/v1/sites/demo-site/releases",
        files={"file": ("bad.txt", b"bad", "text/plain")},
    )
    assert unsupported.status_code == 400


def test_recycle_restore_and_purge(client: TestClient, published_site: dict[str, object]) -> None:
    assert client.delete("/api/v1/sites/demo-site").status_code == 204
    assert client.get("/sites/demo-site/").status_code == 404
    items = client.get("/api/v1/recycle").json()
    assert len(items) == 1
    item_id = items[0]["id"]
    restored = client.post(f"/api/v1/recycle/{item_id}/restore")
    assert restored.status_code == 200
    assert client.get("/sites/demo-site/").status_code == 200
    client.delete("/api/v1/sites/demo-site")
    item_id = client.get("/api/v1/recycle").json()[0]["id"]
    assert client.delete(f"/api/v1/recycle/{item_id}").status_code == 204
    assert client.get("/api/v1/sites/demo-site").status_code == 404
