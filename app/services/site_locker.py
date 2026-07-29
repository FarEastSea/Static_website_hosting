"""Site-level file lock for preventing concurrent deployments.

Uses filesystem-based locking to ensure only one deployment or
deletion operation runs on a given site at a time.
"""

import errno
import os
import time
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path


class SiteLocker:
    """Per-site exclusive lock using filesystem advisory locks.

    Uses lock files with PID-based staleness detection.
    """

    def __init__(self, lock_dir: Path) -> None:
        self.lock_dir = lock_dir
        lock_dir.mkdir(parents=True, exist_ok=True)

    def _lock_path(self, slug: str) -> Path:
        return self.lock_dir / f"{slug}.lock"

    def acquire(self, slug: str, timeout: float = 30.0) -> bool:
        """Try to acquire the lock for *slug*.

        Returns True if the lock was acquired, False if it was already held
        and *timeout* seconds elapsed.
        """
        lock_file = self._lock_path(slug)
        deadline = time.monotonic() + timeout

        while time.monotonic() < deadline:
            try:
                fd = os.open(
                    str(lock_file),
                    os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                    0o644,
                )
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                return True
            except OSError as exc:
                if exc.errno != errno.EEXIST:
                    raise
                # Check for stale lock
                self._clean_stale(slug)
                time.sleep(0.5)

        return False

    def release(self, slug: str) -> None:
        """Release the lock for *slug*."""
        lock_file = self._lock_path(slug)
        try:
            lock_file.unlink(missing_ok=True)
        except OSError:
            pass

    def _clean_stale(self, slug: str) -> None:
        """Remove the lock file if the holding process is dead."""
        lock_file = self._lock_path(slug)
        try:
            pid_text = lock_file.read_text().strip()
            pid = int(pid_text)
            # On Windows, os.kill with signal 0 checks if process exists
            try:
                os.kill(pid, 0)
            except OSError:
                lock_file.unlink(missing_ok=True)
        except (ValueError, OSError):
            lock_file.unlink(missing_ok=True)

    def is_locked(self, slug: str) -> bool:
        """Check if *slug* is currently locked."""
        lock_file = self._lock_path(slug)
        if not lock_file.is_file():
            return False
        self._clean_stale(slug)
        return lock_file.is_file()


@contextmanager
def site_lock(slug: str, locker: SiteLocker, timeout: float = 30.0) -> Generator[bool, None, None]:
    """Context manager for acquiring a site lock.

    Yields True if the lock was acquired, False on timeout.
    """
    acquired = locker.acquire(slug, timeout=timeout)
    try:
        yield acquired
    finally:
        if acquired:
            locker.release(slug)
