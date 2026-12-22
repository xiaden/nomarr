"""When a self-maintained cache may start its next automatic build after failures.

The policy (attempt count and waits) is in ``constants/retry_policy.py``. A manual Build
always runs and starts the count again.
"""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING

from nomarr.helpers.constants.retry_policy import CACHE_BUILD_ATTEMPTS, CACHE_BUILD_RETRY_DELAYS_SECONDS
from nomarr.helpers.time_helper import internal_s

if TYPE_CHECKING:
    from collections.abc import Callable


class AutoBuildRetry:
    """Counts failed automatic builds and says whether another may start now."""

    def __init__(self, clock: Callable[[], float] = lambda: internal_s().value) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._failures = 0
        self._failed_at = 0.0

    @property
    def failures(self) -> int:
        """Builds that failed since the last success or manual build."""
        with self._lock:
            return self._failures

    @property
    def exhausted(self) -> bool:
        """True once every attempt has failed: nothing starts by itself any more."""
        with self._lock:
            return self._failures >= CACHE_BUILD_ATTEMPTS

    def allowed(self) -> bool:
        """Whether an automatic build may start now (no failures yet, or the wait after the last one is over)."""
        with self._lock:
            if self._failures == 0:
                return True
            if self._failures >= CACHE_BUILD_ATTEMPTS:
                return False
            wait = CACHE_BUILD_RETRY_DELAYS_SECONDS[min(self._failures, len(CACHE_BUILD_RETRY_DELAYS_SECONDS)) - 1]
            return self._clock() - self._failed_at >= wait

    def record_failure(self) -> None:
        """A build failed: the next automatic one waits."""
        with self._lock:
            self._failures += 1
            self._failed_at = self._clock()

    def reset(self) -> None:
        """A build succeeded, or someone asked for one: start counting again."""
        with self._lock:
            self._failures = 0
