from pathlib import Path

from fastapi import HTTPException, status

from app import config
from app.database import db_session
from app.models import is_valid_slug, site_row_to_dict
from app.services.release_manager import ReleaseManager


def get_site_by_slug(slug: str, require_active: bool = False) -> dict:
    if not is_valid_slug(slug):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site not found")

    with db_session() as db:
        row = db.execute(
            "SELECT * FROM sites WHERE slug = ? AND (status IS NULL OR status != 'deleted')",
            (slug,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site not found")
    if require_active and not row["is_active"]:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site is not active")
    return site_row_to_dict(row)


def resolve_site_file(slug: str, asset_path: str = "", release_manager: ReleaseManager | None = None) -> Path:
    site = get_site_by_slug(slug, require_active=True)
    root = Path(site["root_dir"]).resolve()
    try:
        root.relative_to(config.SITES_DIR.resolve())
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site storage is invalid") from exc

    # Try release path first, fall back to root_dir for legacy sites
    site_root = root
    if release_manager is not None:
        active_path = release_manager.resolve_active_path(slug)
        if active_path is not None:
            site_root = active_path

    requested = asset_path.strip("/") or site["entry_file"]
    candidate = (site_root / requested).resolve()
    try:
        candidate.relative_to(site_root)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found") from exc

    if candidate.is_dir():
        candidate = candidate / site["entry_file"]
    if not candidate.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")
    return candidate
