import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from app import config
from app.auth import hash_password


def get_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(config.DB_PATH, timeout=10)
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA busy_timeout = 5000")
    connection.execute("PRAGMA synchronous = NORMAL")
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def db_session() -> Iterator[sqlite3.Connection]:
    connection = get_connection()
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_db() -> None:
    config.ensure_directories()
    with db_session() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                is_admin INTEGER NOT NULL DEFAULT 1,
                role TEXT NOT NULL DEFAULT 'admin',
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS sites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                root_dir TEXT NOT NULL,
                entry_file TEXT NOT NULL DEFAULT 'index.html',
                is_active INTEGER NOT NULL DEFAULT 1,
                config_json TEXT NOT NULL DEFAULT '{}',
                status TEXT NOT NULL DEFAULT 'active',
                deleted_at TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS site_links (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_site_id INTEGER NOT NULL,
                target_site_id INTEGER NOT NULL,
                relation TEXT NOT NULL DEFAULT 'related',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(source_site_id, target_site_id, relation),
                FOREIGN KEY(source_site_id) REFERENCES sites(id) ON DELETE CASCADE,
                FOREIGN KEY(target_site_id) REFERENCES sites(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS site_releases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id INTEGER NOT NULL REFERENCES sites(id),
                version INTEGER NOT NULL,
                storage_path TEXT NOT NULL,
                file_count INTEGER DEFAULT 0,
                total_size INTEGER DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'creating',
                created_by INTEGER REFERENCES users(id),
                description TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                activated_at TIMESTAMP,
                UNIQUE(site_id, version)
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor TEXT NOT NULL,
                action TEXT NOT NULL,
                resource_type TEXT NOT NULL,
                resource_id TEXT,
                result TEXT NOT NULL,
                ip_address TEXT,
                request_id TEXT,
                details TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )

        # Migrate existing columns
        _ensure_column(db, "users", "role", "TEXT NOT NULL DEFAULT 'admin'")
        _ensure_column(db, "users", "is_active", "INTEGER NOT NULL DEFAULT 1")
        _ensure_column(db, "users", "updated_at", "TEXT NOT NULL DEFAULT ''")
        db.execute("UPDATE users SET updated_at = created_at WHERE updated_at = ''")

        _ensure_column(db, "sites", "status", "TEXT NOT NULL DEFAULT 'active'")
        _ensure_column(db, "sites", "deleted_at", "TEXT")

        user_count = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        # Explicit environment credentials support automated deployments.
        # Otherwise the first administrator is created in the web setup flow.
        if user_count == 0 and config.ADMIN_USERNAME and config.ADMIN_PASSWORD:
            password_hash, salt = hash_password(config.ADMIN_PASSWORD)
            db.execute(
                """
                INSERT INTO users (username, password_hash, salt, is_admin, role, is_active)
                VALUES (?, ?, ?, 1, 'admin', 1)
                """,
                (config.ADMIN_USERNAME, password_hash, salt),
            )


def _ensure_column(db: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    columns = {row["name"] for row in db.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in columns:
        db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
