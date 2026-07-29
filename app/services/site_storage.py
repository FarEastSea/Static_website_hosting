"""Site storage — file I/O for site management.

Handles initial site upload/extraction and site deletion.
All new uploads (including replaces) go through ReleaseManager
for atomic, versioned deployments.
"""

import datetime
import logging
import shutil
import tempfile
import zipfile
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

from app import config
from app.services.release_manager import ReleaseManager
from app.services.site_locker import SiteLocker

logger = logging.getLogger("ssm.storage")


class SiteStorage:
    """File operations for site lifecycle.

    Write operations (upload, replace) delegate to ReleaseManager
    for atomic, versioned deployments. Delete moves to recycle bin.
    """

    def __init__(
        self,
        storage_root: Path = config.SITES_DIR,
        locker: SiteLocker | None = None,
    ) -> None:
        self.storage_root = storage_root.resolve()
        self.storage_root.mkdir(parents=True, exist_ok=True)
        self.locker = locker or SiteLocker(config.LOCK_DIR)

    async def save_upload(self, upload: UploadFile, slug: str) -> Path:
        """Save an initial upload and create the first release."""
        if not upload.filename:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Upload filename is required")

        # Use ReleaseManager to create the initial release
        manager = ReleaseManager(self.storage_root, self.locker)
        release = manager.create_release(upload, slug, description="Initial upload")

        # For legacy compatibility, also ensure the root_dir exists
        target = (self.storage_root / slug).resolve()
        target.mkdir(parents=True, exist_ok=True)

        # Return the path to the release directory for database storage
        return Path(release["storage_path"])

    def delete_site(self, root_dir: str, slug: str) -> None:
        """Soft-delete: move site directory to recycle bin."""
        root = Path(root_dir).resolve()
        try:
            root.relative_to(self.storage_root)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid site storage path") from exc

        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        recycle_path = config.RECYCLE_DIR / f"{slug}_{timestamp}"
        recycle_path.parent.mkdir(parents=True, exist_ok=True)

        # Move root directory to recycle bin
        if root.exists():
            try:
                shutil.move(str(root), str(recycle_path))
                logger.info("Moved deleted site '%s' files to recycle bin", slug)
            except OSError:
                shutil.rmtree(root, ignore_errors=True)

        # Also remove the slug directory (which may contain releases and symlink)
        site_dir = self.storage_root / slug
        if site_dir.exists():
            try:
                shutil.move(str(site_dir), str(config.RECYCLE_DIR / f"{slug}_site_{timestamp}"))
            except OSError:
                shutil.rmtree(site_dir, ignore_errors=True)

    async def replace_site(self, upload: UploadFile, slug: str, mode: str = "incremental") -> Path:
        """Replace site files by creating a new release.

        The *mode* parameter is accepted for API compatibility but both
        modes now create a full, atomic release. Incremental vs full
        distinction is deprecated in favor of versioned releases where
        each deployment is a complete, independent snapshot.
        """
        manager = ReleaseManager(self.storage_root, self.locker)
        description = f"Replace ({mode})"
        release = manager.create_release(upload, slug, description=description)
        return Path(release["storage_path"])
