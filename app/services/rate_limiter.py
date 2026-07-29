"""Rate limiter for login attempts.

Simple in-memory sliding-window implementation.
Keyed by ``ip:username`` to prevent brute-force attacks.
"""

import time
from collections import defaultdict


class RateLimiter:
    """Sliding-window rate limiter.

    Tracks attempts per key within a time window.
    Thread-safe for single-process use; for multi-worker deployments,
    replace with a Redis-backed implementation.
    """

    def __init__(self) -> None:
        self._attempts: dict[str, list[float]] = defaultdict(list)

    def is_allowed(self, key: str, max_attempts: int = 5, window_seconds: int = 60) -> bool:
        """Check if *key* is allowed to proceed.

        Returns True if under the limit, False if rate-limited.
        """
        now = time.time()
        cutoff = now - window_seconds

        # Prune old entries
        self._attempts[key] = [t for t in self._attempts[key] if t > cutoff]

        if len(self._attempts[key]) >= max_attempts:
            return False

        self._attempts[key].append(now)
        return True

    def remaining(self, key: str, max_attempts: int = 5, window_seconds: int = 60) -> int:
        """Return how many more attempts are allowed in the current window."""
        now = time.time()
        cutoff = now - window_seconds
        self._attempts[key] = [t for t in self._attempts[key] if t > cutoff]
        return max(0, max_attempts - len(self._attempts[key]))

    def reset(self, key: str) -> None:
        """Clear all attempts for *key* (e.g. after successful login)."""
        self._attempts.pop(key, None)
