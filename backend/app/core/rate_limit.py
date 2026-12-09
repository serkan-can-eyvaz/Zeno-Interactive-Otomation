"""In-memory login rate limiting.

This protects a single backend process against password guessing. When the
service is scaled horizontally this should move to a shared store (e.g.
Redis); Task 02 runs a single modular-monolith instance.
"""

from __future__ import annotations

import time
from collections import defaultdict, deque


class LoginRateLimiter:
    def __init__(self, max_attempts: int, window_seconds: int) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._failures: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, key: str, now: float) -> deque[float]:
        failures = self._failures[key]
        cutoff = now - self.window_seconds
        while failures and failures[0] <= cutoff:
            failures.popleft()
        return failures

    def retry_after(self, key: str) -> int:
        """Return seconds until another attempt is allowed (0 if allowed)."""
        now = time.monotonic()
        failures = self._prune(key, now)
        if len(failures) < self.max_attempts:
            return 0
        return max(1, int(self.window_seconds - (now - failures[0])) + 1)

    def record_failure(self, key: str) -> None:
        now = time.monotonic()
        self._prune(key, now)
        self._failures[key].append(now)

    def reset(self, key: str) -> None:
        self._failures.pop(key, None)

    def reset_all(self) -> None:
        self._failures.clear()
