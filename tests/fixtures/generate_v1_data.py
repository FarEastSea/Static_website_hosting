from __future__ import annotations

import base64
import hashlib
import json
import sqlite3
from pathlib import Path


def legacy_password(password: str, salt: bytes) -> tuple[str, str]:
    encoded_salt = base64.urlsafe_b64encode(salt).decode()
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), encoded_salt.encode(), 120_000)
    return base64.urlsafe_b64encode(digest).decode(), encoded_salt


def _write_release(root: Path, version: int, body: str) -> Path:
    path = root / "releases" / str(version)
    path.mkdir(parents=True)
    (path / "index.html").write_text(body, encoding="utf-8")
    (path / "assets").mkdir()
    (path / "assets" / "app.js").write_text(f"version={version}", encoding="utf-8")
    return path


def generate_v1_data(root: Path) -> Path:
    root.mkdir(parents=True)
    database = root / "app.db"
    connection = sqlite3.connect(database)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.executescript("""
        CREATE TABLE users (
            id INTEGER PRIMARY KEY, username TEXT UNIQUE, password_hash TEXT, salt TEXT,
            is_admin INTEGER, role TEXT, is_active INTEGER, created_at TEXT, updated_at TEXT
        );
        CREATE TABLE sites (
            id INTEGER PRIMARY KEY, slug TEXT UNIQUE, name TEXT, description TEXT,
            root_dir TEXT, entry_file TEXT, is_active INTEGER, config_json TEXT,
            status TEXT, deleted_at TEXT, created_at TEXT, updated_at TEXT
        );
        CREATE TABLE site_releases (
            id INTEGER PRIMARY KEY, site_id INTEGER, version INTEGER, storage_path TEXT,
            file_count INTEGER, total_size INTEGER, status TEXT, created_by INTEGER,
            description TEXT, created_at TEXT, activated_at TEXT
        );
        CREATE TABLE site_links (
            id INTEGER PRIMARY KEY, source_site_id INTEGER, target_site_id INTEGER,
            relation TEXT, created_at TEXT
        );
        CREATE TABLE audit_logs (
            id INTEGER PRIMARY KEY, actor TEXT, action TEXT, resource_type TEXT,
            resource_id TEXT, result TEXT, ip_address TEXT, request_id TEXT,
            details TEXT, created_at TEXT
        );
        """)
    password_hash, salt = legacy_password("legacy-password", b"0123456789abcdef")
    connection.executemany(
        "INSERT INTO users VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (1, "admin", password_hash, salt, 1, "admin", 1, "2024-01-01", "2024-01-01"),
            (2, "editor", password_hash, salt, 0, "editor", 1, "2024-01-02", "2024-01-02"),
        ],
    )

    alpha_root = root / "sites" / "alpha"
    alpha_one = _write_release(alpha_root, 1, "<h1>alpha one</h1>")
    alpha_two = _write_release(alpha_root, 2, "<h1>alpha two</h1>")
    legacy_root = root / "sites" / "legacy-site" / "current"
    legacy_root.mkdir(parents=True)
    (legacy_root / "index.html").write_text("<h1>legacy fallback</h1>", encoding="utf-8")
    deleted_root = root / "sites" / "deleted-site"
    deleted_release = _write_release(deleted_root, 1, "<h1>deleted</h1>")
    connection.executemany(
        "INSERT INTO sites VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                1,
                "alpha",
                "Alpha",
                "main site",
                str(alpha_root),
                "index.html",
                1,
                json.dumps({"entry_file": "index.html", "theme": "legacy"}),
                "active",
                None,
                "2024-01-01",
                "2024-01-03",
            ),
            (
                2,
                "legacy-site",
                "Legacy",
                "fallback site",
                str(legacy_root),
                "index.html",
                1,
                "{}",
                "active",
                None,
                "2024-01-02",
                "2024-01-03",
            ),
            (
                3,
                "deleted-site",
                "Deleted",
                "soft deleted",
                str(deleted_root),
                "index.html",
                0,
                "{}",
                "deleted",
                "2024-02-01",
                "2024-01-03",
                "2024-02-01",
            ),
        ],
    )
    connection.executemany(
        "INSERT INTO site_releases VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (1, 1, 1, str(alpha_one), 99, 99, "archived", 1, "one", "2024-01-01", None),
            (2, 1, 2, str(alpha_two), 99, 99, "active", 1, "two", "2024-01-02", "2024-01-02"),
            (
                3,
                3,
                1,
                str(deleted_release),
                99,
                99,
                "active",
                2,
                "deleted",
                "2024-01-03",
                "2024-01-03",
            ),
        ],
    )
    connection.execute("INSERT INTO site_links VALUES (1, 1, 2, 'related', '2024-01-03')")
    connection.executemany(
        "INSERT INTO audit_logs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                1,
                "admin",
                "site.create",
                "site",
                "alpha",
                "success",
                "127.0.0.1",
                "r1",
                '{"old": true}',
                "2024-01-01",
            ),
            (
                2,
                "editor",
                "release.publish",
                "release",
                "3",
                "success",
                "127.0.0.2",
                "r2",
                "plain legacy detail",
                "2024-01-03",
            ),
        ],
    )
    connection.commit()
    connection.close()

    recycle = root / "recycle_bin" / "old-site_site_20240110_120000"
    recycle.mkdir(parents=True)
    (recycle / "index.html").write_text("recycled", encoding="utf-8")
    return root
