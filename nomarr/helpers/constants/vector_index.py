"""Build settings of the per-backbone cold-tier HNSW indexes."""

from __future__ import annotations

#: PostgreSQL maintenance_work_mem for an HNSW build or rebuild, so construction stays in RAM.
HNSW_BUILD_MEMORY = "2GB"

#: Seconds between tries for the one-build-per-backbone advisory lock. The lock is polled, never
#: waited for in a statement: a waiting statement holds a snapshot that blocks the other session's
#: CREATE INDEX CONCURRENTLY, which then deadlocks with it.
HNSW_LOCK_POLL_SECONDS = 0.2
