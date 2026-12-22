"""Lock timings of the idle vector promotion."""

from __future__ import annotations

#: A promotion lock older than this (ms) belongs to a crashed worker and is reaped (10 minutes).
PROMOTION_STALE_LOCK_MS = 600_000

#: How long a worker holds the promotion lock for one backbone, in seconds (30 minutes).
PROMOTION_LOCK_TTL_SECONDS = 1800
