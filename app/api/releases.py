"""Release management API endpoints.

Provides versioned release lifecycle for sites:
- List release history
- Activate (rollback to) a specific release
- View release details
- Delete an old release
"""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from app.auth import require_admin
from app.database import db_session
from app.models import is_valid_slug, site_row_to_dict
from app.services.release_manager import ReleaseManager
from app.services.site_locker import SiteLocker

router = APIRouter(prefix="/api/sites/{slug}/releases", tags=["releases"])

# Injected from main.py
_manager: ReleaseManager | None = None


def get_manager() -> ReleaseManager:
    if _manager is None:
        raise RuntimeError("ReleaseManager not initialized")
    return _manager


def set_manager(manager: ReleaseManager) -> None:
    global _manager
    _manager = manager


@router.get("")
def list_releases(
    slug: str,
    user: dict = Depends(require_admin),
) -> list[dict]:
    """List all releases for a site, newest first."""
    if not is_valid_slug(slug):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site not found")
    return get_manager().list_releases(slug)


@router.get("/{release_id}")
def get_release(
    slug: str,
    release_id: int,
    user: dict = Depends(require_admin),
) -> dict:
    """Get details of a specific release."""
    if not is_valid_slug(slug):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site not found")
    return get_manager().get_release(slug, release_id)


@router.post("/{release_id}/activate", status_code=status.HTTP_200_OK)
def activate_release(
    slug: str,
    release_id: int,
    user: dict = Depends(require_admin),
) -> dict:
    """Activate a specific release (used for rollback).

    Switches the site's active symlink to the given release.
    """
    if not is_valid_slug(slug):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site not found")
    return get_manager().activate_release(slug, release_id)


@router.delete("/{release_id}", status_code=status.HTTP_200_OK)
def delete_release(
    slug: str,
    release_id: int,
    user: dict = Depends(require_admin),
) -> dict:
    """Delete a release (only allowed for non-active releases)."""
    if not is_valid_slug(slug):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site not found")
    get_manager().delete_release(slug, release_id)
    return {"ok": True}
