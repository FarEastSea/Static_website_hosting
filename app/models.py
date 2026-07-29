import json
import re
from pathlib import Path
from sqlite3 import Row
from typing import Any

SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}[a-z0-9]$")


def is_valid_slug(slug: str) -> bool:
    return bool(SLUG_PATTERN.fullmatch(slug))


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    if len(slug) < 3:
        slug = "site"
    return slug[:64].strip("-")


def site_row_to_dict(row: Row) -> dict[str, Any]:
    config_json = json.loads(row["config_json"] or "{}")
    keys = row.keys()
    result = {
        "id": row["id"],
        "slug": row["slug"],
        "name": row["name"],
        "description": row["description"],
        "root_dir": row["root_dir"],
        "entry_file": row["entry_file"],
        "is_active": bool(row["is_active"]),
        "status": row["status"] if "status" in keys else "active",
        "config": config_json,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "url": f"/sites/{row['slug']}/",
        "runtime_config_url": f"/api/runtime/{row['slug']}.json",
    }
    if "deleted_at" in keys:
        result["deleted_at"] = row["deleted_at"]
    return result


def public_site_payload(row: Row) -> dict[str, Any]:
    return {
        "slug": row["slug"],
        "name": row["name"],
        "description": row["description"],
        "url": f"/sites/{row['slug']}/",
    }


def site_root_is_inside_storage(path: str, storage_root: Path) -> bool:
    try:
        Path(path).resolve().relative_to(storage_root.resolve())
        return True
    except ValueError:
        return False
