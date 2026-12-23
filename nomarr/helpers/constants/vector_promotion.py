"""Lock timings of the idle vector promotion."""

from __future__ import annotations

#: How long a worker holds the promotion lock for one backbone, in seconds (30 minutes). A lock past it belongs to a crashed worker and is reaped.
PROMOTION_LOCK_TTL_SECONDS = 1800
