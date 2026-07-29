"""Release Manager — versioned atomic site deployments.

Replaces direct filesystem overwrites with a staging + atomic switch model.
Each upload or replace creates a numbered release; the active release
determines which files are served to visitors. Failed releases roll back
automatically.
"""

import json
import logging
import os
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from fastapi import HTTPException, UploadFile, status

from app import config
from app.database import db_session
from app.services.site_locker import SiteLocker, site_lock

logger = logging.getLogger("ssm.release")

RELEASES_SUBDIR = "releases"
STAGING_SUBDIR = "staging"
ACTIVE_SYMLINK = "current"

# Windows without Developer Mode cannot create symlinks without admin.
# Fall back to directory copy when symlink creation fails.
def _atomic_switch(target: Path, link_path: Path, abs_target: Path | None = None) -> None:
    """Atomically switch *link_path* to point at *target*.

    Tries a symlink first (fast, atomic); falls back to directory copy
    on platforms where symlinks are unavailable.
    *abs_target* is the absolute path used for the copy fallback.
    """
    if link_path.is_symlink() or link_path.is_dir():
        if link_path.is_symlink():
            link_path.unlink()
        else:
            shutil.rmtree(str(link_path))

    try:
        link_path.symlink_to(target)
    except OSError:
        # Symlink not supported — copy directory instead
        logger.warning("Symlink not supported, falling back to copy for %s", link_path)
        source = abs_target or target
        shutil.copytree(source, link_path, dirs_exist_ok=True)


class ReleaseManager:
    """Manage versioned releases for a site.

    Directory layout::

        data/sites/{slug}/
            staging/          # temporary extraction directory
            releases/
                1/            # extracted site files
                2/
                …
            current -> releases/3/   # symlink to active release
    """

    def __init__(self, storage_root: Path, locker: SiteLocker) -> None:
        self.storage_root = storage_root.resolve()
        self.locker = locker

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def create_release(
        self,
        file: UploadFile,
        slug: str,
        description: str = "",
        created_by: int | None = None,
    ) -> dict[str, Any]:
        """Upload a file and create a new release.

        Steps:
        1. Validate and extract to a staging directory.
        2. Create a database record (status = ``'creating'``).
        3. Atomically switch to the new release.
        4. Update the database record to ``'active'``.
        5. On any failure, roll back and clean up.
        """
        with site_lock(slug, self.locker, timeout=60.0) as acquired:
            if not acquired:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Site '{slug}' is currently being deployed. Try again later.",
                )
            return self._create_release_locked(file, slug, description, created_by)

    def activate_release(self, slug: str, release_id: int) -> dict[str, Any]:
        """Switch a site to an existing release (used for rollback)."""
        with site_lock(slug, self.locker, timeout=30.0) as acquired:
            if not acquired:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Site '{slug}' is busy. Try again later.",
                )
            return self._activate_release_locked(slug, release_id)

    def list_releases(self, slug: str) -> list[dict[str, Any]]:
        """Return all releases for a site, newest first."""
        with db_session() as db:
            site = db.execute("SELECT id FROM sites WHERE slug = ?", (slug,)).fetchone()
            if site is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site not found")

            rows = db.execute(
                """
                SELECT r.id, r.version, r.file_count, r.total_size, r.status,
                       r.description, r.created_at, r.activated_at, u.username AS created_by_name
                FROM site_releases r
                LEFT JOIN users u ON r.created_by = u.id
                WHERE r.site_id = ?
                ORDER BY r.version DESC
                """,
                (site["id"],),
            ).fetchall()

        return [dict(row) for row in rows]

    def get_release(self, slug: str, release_id: int) -> dict[str, Any]:
        """Return a specific release."""
        with db_session() as db:
            row = db.execute(
                """
                SELECT r.*, u.username AS created_by_name
                FROM site_releases r
                JOIN sites s ON r.site_id = s.id
                LEFT JOIN users u ON r.created_by = u.id
                WHERE s.slug = ? AND r.id = ?
                """,
                (slug, release_id),
            ).fetchone()
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Release not found")
        return dict(row)

    def delete_release(self, slug: str, release_id: int) -> None:
        """Delete a release record and its files (only if not active)."""
        with db_session() as db:
            row = db.execute(
                """
                SELECT r.* FROM site_releases r
                JOIN sites s ON r.site_id = s.id
                WHERE s.slug = ? AND r.id = ?
                """,
                (slug, release_id),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Release not found")
            if row["status"] == "active":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot delete the active release. Activate another release first.",
                )
            db.execute("DELETE FROM site_releases WHERE id = ?", (release_id,))

        # Remove files
        release_path = self._release_path(slug, row["version"])
        shutil.rmtree(release_path, ignore_errors=True)

    def resolve_active_path(self, slug: str) -> Path | None:
        """Return the filesystem path of the active release, or None."""
        site_dir = self._site_dir(slug)
        current_link = site_dir / ACTIVE_SYMLINK
        if current_link.is_symlink() and current_link.resolve().is_dir():
            return current_link.resolve()
        if current_link.is_dir() and not current_link.is_symlink():
            # Fallback copy (used when symlinks not available)
            return current_link
        return None

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _create_release_locked(
        self,
        file: UploadFile,
        slug: str,
        description: str,
        created_by: int | None,
    ) -> dict[str, Any]:
        site_dir = self._site_dir(slug)

        # Ensure the sites table record exists
        with db_session() as db:
            site = db.execute("SELECT id, name FROM sites WHERE slug = ?", (slug,)).fetchone()
            if site is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site not found")
            site_id = site["id"]

            # Determine next version number
            last = db.execute(
                "SELECT MAX(version) AS max_ver FROM site_releases WHERE site_id = ?",
                (site_id,),
            ).fetchone()
            next_version = (last["max_ver"] or 0) + 1

        staging_dir = site_dir / STAGING_SUBDIR
        release_created = False

        # Save uploaded file to temp
        temp_path = self._save_upload_temp(file)

        try:
            # Validate and extract to staging
            staging_dir = site_dir / STAGING_SUBDIR
            self._clean_staging(staging_dir)
            content_root = self._extract_to(temp_path, staging_dir)

            # Compute manifest
            manifest = self._build_manifest(content_root)
            file_count = len(manifest)
            total_size = sum(m["size"] for m in manifest)

            # Check limits
            if file_count > config.MAX_FILES_PER_SITE:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=f"Too many files ({file_count}) — max is {config.MAX_FILES_PER_SITE}",
                )

            # Insert database record (status = 'creating')
            with db_session() as db:
                db.execute(
                    """
                    INSERT INTO site_releases
                        (site_id, version, storage_path, file_count, total_size,
                         status, created_by, description)
                    VALUES (?, ?, ?, ?, ?, 'creating', ?, ?)
                    """,
                    (site_id, next_version, str(content_root), file_count, total_size, created_by, description),
                )
            release_created = True

            # Atomically switch
            final_path = self._release_path(slug, next_version)
            final_path.parent.mkdir(parents=True, exist_ok=True)

            # Remove stale destination if present
            if final_path.exists():
                shutil.rmtree(str(final_path))

            # Move staging to final release directory (same filesystem = cheap)
            shutil.move(str(content_root), str(final_path))

            # Update storage_path in database to point to final location
            with db_session() as db:
                db.execute(
                    "UPDATE site_releases SET storage_path = ? WHERE site_id = ? AND version = ?",
                    (str(final_path), site_id, next_version),
                )

            # Atomically switch current -> new release
            rel_path = Path(RELEASES_SUBDIR) / str(next_version)
            current_link = site_dir / ACTIVE_SYMLINK
            _atomic_switch(rel_path, current_link, abs_target=final_path)

            # Mark as active in database
            with db_session() as db:
                # Deactivate previous active releases
                db.execute(
                    "UPDATE site_releases SET status = 'inactive' WHERE site_id = ? AND status = 'active'",
                    (site_id,),
                )
                db.execute(
                    "UPDATE site_releases SET status = 'active', activated_at = CURRENT_TIMESTAMP WHERE site_id = ? AND version = ?",
                    (site_id, next_version),
                )

                # Update sites table
                db.execute(
                    "UPDATE sites SET updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (site_id,),
                )

                row = db.execute(
                    """
                    SELECT r.*, u.username AS created_by_name
                    FROM site_releases r
                    LEFT JOIN users u ON r.created_by = u.id
                    WHERE r.site_id = ? AND r.version = ?
                    """,
                    (site_id, next_version),
                ).fetchone()

            # Prune old releases
            self._prune_old_releases(slug, site_id)

            logger.info("Release %s#%d created successfully", slug, next_version)
            return dict(row)

        except HTTPException:
            self._clean_staging(staging_dir)
            self._discard_failed_release(site_id, next_version, slug, release_created)
            raise
        except Exception:
            logger.exception("Release creation failed for %s", slug)
            self._clean_staging(staging_dir)
            self._discard_failed_release(site_id, next_version, slug, release_created)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Release creation failed. The site has not been modified.",
            )
        finally:
            temp_path.unlink(missing_ok=True)

    def _discard_failed_release(
        self, site_id: int, version: int, slug: str, release_created: bool
    ) -> None:
        """Remove artifacts from a release that never became active."""
        if not release_created:
            return
        with db_session() as db:
            db.execute(
                "DELETE FROM site_releases WHERE site_id = ? AND version = ? AND status = 'creating'",
                (site_id, version),
            )
        shutil.rmtree(self._release_path(slug, version), ignore_errors=True)

    def _activate_release_locked(self, slug: str, release_id: int) -> dict[str, Any]:
        with db_session() as db:
            row = db.execute(
                """
                SELECT r.* FROM site_releases r
                JOIN sites s ON r.site_id = s.id
                WHERE s.slug = ? AND r.id = ?
                """,
                (slug, release_id),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Release not found")
            if row["status"] == "creating":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot activate a release that is still being created.",
                )

            release_path = Path(row["storage_path"])
            if not release_path.is_dir():
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Release files not found on disk.",
                )

            # Atomically switch current -> release
            site_dir = self._site_dir(slug)
            current_link = site_dir / ACTIVE_SYMLINK
            rel_to_site = release_path.relative_to(site_dir)
            _atomic_switch(rel_to_site, current_link, abs_target=release_path)

            # Update database
            db.execute(
                "UPDATE site_releases SET status = 'inactive' WHERE site_id = ? AND status = 'active'",
                (row["site_id"],),
            )
            db.execute(
                "UPDATE site_releases SET status = 'active', activated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (release_id,),
            )
            db.execute("UPDATE sites SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (row["site_id"],))

            updated = db.execute(
                """
                SELECT r.*, u.username AS created_by_name
                FROM site_releases r
                LEFT JOIN users u ON r.created_by = u.id
                WHERE r.id = ?
                """,
                (release_id,),
            ).fetchone()

        logger.info("Release %s#%d activated", slug, release_id)
        return dict(updated)

    # ------------------------------------------------------------------
    # File helpers
    # ------------------------------------------------------------------

    def _site_dir(self, slug: str) -> Path:
        return (self.storage_root / slug).resolve()

    def _release_path(self, slug: str, version: int) -> Path:
        return self._site_dir(slug) / RELEASES_SUBDIR / str(version)

    def _staging_path(self, slug: str) -> Path:
        return self._site_dir(slug) / STAGING_SUBDIR

    def _save_upload_temp(self, upload: UploadFile) -> Path:
        """Save the uploaded file to a temporary file on disk."""
        if not upload.filename:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Upload filename is required")

        filename = upload.filename.lower()

        if filename.endswith(".html") or filename.endswith(".htm"):
            # Single HTML file — save as-is, will be wrapped later
            suffix = ".html"
        elif filename.endswith(".zip"):
            suffix = ".zip"
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only .zip and .html uploads are supported",
            )

        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
        temp_path = Path(temp_file.name)

        size = 0
        while chunk := upload.file.read(1024 * 1024):
            size += len(chunk)
            if size > config.MAX_UPLOAD_BYTES:
                temp_path.unlink(missing_ok=True)
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail="Upload is too large",
                )
            temp_file.write(chunk)
        temp_file.close()

        return temp_path

    def _extract_to(self, zip_path: Path, target: Path) -> Path:
        """Extract a ZIP file to *target*, or copy a single HTML file.

        Returns the content root directory (handles single-top-level-dir case).
        """
        if zip_path.suffix == ".html":
            target.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(zip_path), str(target / "index.html"))
            return target

        if not zipfile.is_zipfile(zip_path):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is not a valid zip",
            )

        temp_extract = Path(tempfile.mkdtemp(prefix="extract-", dir=target.parent if target.parent.exists() else None))
        try:
            with zipfile.ZipFile(zip_path) as archive:
                self._validate_archive(archive)
                archive.extractall(temp_extract)

            content_root = self._find_content_root(temp_extract)
            if not (content_root / "index.html").is_file():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Site package must contain index.html",
                )

            # Move to final staging location
            target.mkdir(parents=True, exist_ok=True)
            for item in content_root.iterdir():
                dest = target / item.name
                if item.is_dir():
                    shutil.copytree(item, dest, dirs_exist_ok=True)
                else:
                    shutil.copy2(item, dest)

            return target

        except HTTPException:
            raise
        except zipfile.BadZipFile as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is not a valid zip",
            ) from exc
        finally:
            if temp_extract.exists():
                shutil.rmtree(temp_extract, ignore_errors=True)

    def _validate_archive(self, archive: zipfile.ZipFile) -> None:
        """Validate ZIP archive for safety and compliance."""
        total_size = 0
        file_count = 0
        for member in archive.infolist():
            member_path = Path(member.filename)
            if member_path.is_absolute() or ".." in member_path.parts:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Zip contains unsafe paths",
                )
            if member.file_size < 0:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Zip contains invalid file sizes",
                )
            total_size += member.file_size
            if total_size > config.MAX_UNZIPPED_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail="Unzipped site is too large",
                )
            file_count += 1

    def _find_content_root(self, extracted_root: Path) -> Path:
        """Detect the actual content root, handling single-wrapper directories."""
        if (extracted_root / "index.html").is_file():
            return extracted_root

        children = [child for child in extracted_root.iterdir() if child.name != "__MACOSX"]
        directories = [child for child in children if child.is_dir()]
        files = [child for child in children if child.is_file()]

        if not files and len(directories) == 1 and (directories[0] / "index.html").is_file():
            return directories[0]

        return extracted_root

    def _build_manifest(self, root: Path) -> list[dict[str, Any]]:
        """Build a manifest of all files in the release."""
        manifest = []
        for path in root.rglob("*"):
            if path.is_file():
                manifest.append({
                    "path": str(path.relative_to(root)),
                    "size": path.stat().st_size,
                })
        return manifest

    def _clean_staging(self, staging_dir: Path) -> None:
        """Remove the staging directory if it exists."""
        if staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)

    def _prune_old_releases(self, slug: str, site_id: int) -> None:
        """Remove excess releases beyond the configured limit."""
        with db_session() as db:
            old_rows = db.execute(
                """
                SELECT id, version, storage_path FROM site_releases
                WHERE site_id = ? AND status != 'creating'
                ORDER BY version DESC
                LIMIT -1 OFFSET ?
                """,
                (site_id, config.MAX_RELEASES_PER_SITE),
            ).fetchall()

            for row in old_rows:
                db.execute("DELETE FROM site_releases WHERE id = ?", (row["id"],))
                release_path = Path(row["storage_path"])
                if release_path.exists():
                    shutil.rmtree(release_path, ignore_errors=True)
