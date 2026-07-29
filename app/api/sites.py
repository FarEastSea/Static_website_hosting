import json
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
    status,
)
from pydantic import BaseModel, Field

from app import config
from app.auth import require_admin
from app.database import db_session
from app.models import is_valid_slug, site_row_to_dict, slugify
from app.services.audit import AuditEntry
from app.services.audit import log as audit_log
from app.services.release_manager import ReleaseManager
from app.services.site_storage import SiteStorage

router = APIRouter(prefix="/api/sites", tags=["sites"])


class SiteUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    is_active: bool | None = None
    config: dict | None = None


class SiteLinkRequest(BaseModel):
    target_slug: str = Field(min_length=3, max_length=64)
    relation: str = Field(default="related", max_length=50)


# Storage and release manager — injected from main.py
_storage: SiteStorage | None = None
_release_manager: ReleaseManager | None = None


def _init(
    storage: SiteStorage,
    release_manager: ReleaseManager,
) -> None:
    global _storage, _release_manager
    _storage = storage
    _release_manager = release_manager


@router.get("")
def list_sites(user: dict = Depends(require_admin)) -> list[dict]:
    with db_session() as db:
        rows = db.execute(
            "SELECT * FROM sites WHERE (status IS NULL OR status != 'deleted') ORDER BY created_at DESC"
        ).fetchall()
    return [site_row_to_dict(row) for row in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
async def upload_site(
    request: Request,
    file: Annotated[UploadFile, File()],
    name: Annotated[str, Form()],
    slug: Annotated[str | None, Form()] = None,
    description: Annotated[str, Form()] = "",
    user_arg: dict = Depends(require_admin),
) -> dict:
    final_slug = slugify(slug or name)
    if not is_valid_slug(final_slug):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Slug must use lowercase letters, numbers, and hyphens, with 3-64 characters",
        )

    with db_session() as db:
        existing = db.execute("SELECT id FROM sites WHERE slug = ?", (final_slug,)).fetchone()
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Slug already exists")

    # Create the site record first, then create the first release
    root = config.SITES_DIR / final_slug
    root.mkdir(parents=True, exist_ok=True)

    try:
        with db_session() as db:
            row = db.execute(
                """
                INSERT INTO sites (slug, name, description, root_dir, entry_file, is_active, config_json)
                VALUES (?, ?, ?, ?, 'index.html', 1, '{}')
                RETURNING *
                """,
                (final_slug, name.strip(), description.strip(), str(root)),
            ).fetchone()
    except Exception:
        _storage.delete_site(str(root), final_slug)
        raise

    # Create initial release via ReleaseManager
    try:
        _release_manager.create_release(
            file,
            final_slug,
            description="Initial upload",
            created_by=user_arg["id"],
        )
    except Exception as exc:
        # A failed first deployment must not reserve the slug or leave an
        # unusable site record behind.
        _storage.delete_site(str(root), final_slug)
        with db_session() as db:
            db.execute("DELETE FROM sites WHERE id = ?", (row["id"],))
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to process uploaded file",
        ) from exc

    audit_log(
        AuditEntry(
            actor=user_arg["username"],
            action="site.create",
            resource_type="site",
            resource_id=final_slug,
            request_id=getattr(request.state, "request_id", None) if request else None,
        )
    )

    return site_row_to_dict(row)


@router.patch("/{slug}")
def update_site(
    slug: str,
    payload: SiteUpdate,
    user_arg: dict = Depends(require_admin),
) -> dict:
    if not is_valid_slug(slug):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site not found")

    updates = []
    values: list = []
    if payload.name is not None:
        name_clean = payload.name.strip()
        if not name_clean:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Name cannot be empty")
        updates.append("name = ?")
        values.append(name_clean)
    if payload.description is not None:
        updates.append("description = ?")
        values.append(payload.description.strip())
    if payload.is_active is not None:
        updates.append("is_active = ?")
        values.append(1 if payload.is_active else 0)
    if payload.config is not None:
        updates.append("config_json = ?")
        values.append(json.dumps(payload.config, ensure_ascii=False))

    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No changes provided")

    updates.append("updated_at = CURRENT_TIMESTAMP")
    values.append(slug)

    with db_session() as db:
        row = db.execute(
            f"UPDATE sites SET {', '.join(updates)} WHERE slug = ? AND (status IS NULL OR status != 'deleted') RETURNING *",
            values,
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site not found")

    audit_log(
        AuditEntry(
            actor=user_arg["username"],
            action="site.update",
            resource_type="site",
            resource_id=slug,
            request_id=getattr(user_arg, "request_id", None),
        )
    )

    return site_row_to_dict(row)


@router.delete("/{slug}")
def delete_site(
    slug: str,
    request: Request,
    user_arg: dict = Depends(require_admin),
) -> dict:
    if not is_valid_slug(slug):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site not found")

    with db_session() as db:
        row = db.execute(
            "SELECT * FROM sites WHERE slug = ? AND (status IS NULL OR status != 'deleted')",
            (slug,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site not found")

        # Soft-delete: update status, keep the record
        db.execute(
            "UPDATE sites SET status = 'deleted', deleted_at = CURRENT_TIMESTAMP, is_active = 0 WHERE slug = ?",
            (slug,),
        )

    # Move files to recycle bin
    _storage.delete_site(row["root_dir"], slug)

    audit_log(
        AuditEntry(
            actor=user_arg["username"],
            action="site.delete",
            resource_type="site",
            resource_id=slug,
            ip_address=request.client.host if request.client else None,
            request_id=getattr(request.state, "request_id", None),
        )
    )

    return {"ok": True}


@router.post("/{slug}/replace", status_code=status.HTTP_200_OK)
async def replace_site_files(
    slug: str,
    file: Annotated[UploadFile, File()],
    mode: Annotated[str, Form()] = "incremental",
    user_arg: dict = Depends(require_admin),
    request: Request = None,
) -> dict:
    if not is_valid_slug(slug):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site not found")
    if mode not in ("incremental", "full"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Mode must be 'incremental' or 'full'")

    with db_session() as db:
        row = db.execute(
            "SELECT * FROM sites WHERE slug = ? AND (status IS NULL OR status != 'deleted')",
            (slug,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site not found")

    # Create a new release via ReleaseManager
    release = _release_manager.create_release(
        file,
        slug,
        description=f"Replace ({mode})",
        created_by=user_arg["id"],
    )

    # Update the sites table
    with db_session() as db:
        db.execute("UPDATE sites SET updated_at = CURRENT_TIMESTAMP WHERE slug = ?", (slug,))
        row = db.execute(
            "SELECT * FROM sites WHERE slug = ? AND (status IS NULL OR status != 'deleted')",
            (slug,),
        ).fetchone()

    audit_log(
        AuditEntry(
            actor=user_arg["username"],
            action="site.replace",
            resource_type="site",
            resource_id=slug,
            details=f"mode={mode}, release=#{release.get('version', '?')}",
            request_id=getattr(request.state, "request_id", None) if request else None,
        )
    )

    return site_row_to_dict(row)


@router.post("/{slug}/links")
def create_site_link(
    slug: str,
    payload: SiteLinkRequest,
    user_arg: dict = Depends(require_admin),
) -> dict:
    if not is_valid_slug(slug) or not is_valid_slug(payload.target_slug):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid slug")
    if slug == payload.target_slug:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot link a site to itself")

    relation = payload.relation.strip() or "related"
    with db_session() as db:
        source = db.execute("SELECT id FROM sites WHERE slug = ? AND (status IS NULL OR status != 'deleted')", (slug,)).fetchone()
        target = db.execute(
            "SELECT id FROM sites WHERE slug = ? AND (status IS NULL OR status != 'deleted')",
            (payload.target_slug,),
        ).fetchone()
        if source is None or target is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site not found")
        db.execute(
            """
            INSERT OR IGNORE INTO site_links (source_site_id, target_site_id, relation)
            VALUES (?, ?, ?)
            """,
            (source["id"], target["id"], relation),
        )

    audit_log(
        AuditEntry(
            actor=user_arg["username"],
            action="site.link.create",
            resource_type="site_link",
            resource_id=f"{slug}->{payload.target_slug}",
            request_id=getattr(user_arg, "request_id", None),
        )
    )

    return {"ok": True}


@router.delete("/{slug}/links/{target_slug}")
def delete_site_link(
    slug: str,
    target_slug: str,
    user_arg: dict = Depends(require_admin),
) -> dict:
    with db_session() as db:
        db.execute(
            """
            DELETE FROM site_links
            WHERE source_site_id = (SELECT id FROM sites WHERE slug = ?)
              AND target_site_id = (SELECT id FROM sites WHERE slug = ?)
            """,
            (slug, target_slug),
        )

    audit_log(
        AuditEntry(
            actor=user_arg["username"],
            action="site.link.delete",
            resource_type="site_link",
            resource_id=f"{slug}->{target_slug}",
            request_id=getattr(user_arg, "request_id", None),
        )
    )

    return {"ok": True}

