"""Build settings of the per-backbone cold-tier HNSW indexes."""

from __future__ import annotations

#: PostgreSQL maintenance_work_mem for an HNSW build or rebuild, so construction stays in RAM.
HNSW_BUILD_MEMORY = "2GB"

#: Seconds between tries for the one-build-per-backbone advisory lock. The lock is polled, never
#: waited for in a statement: a waiting statement holds a snapshot that blocks the other session's
#: CREATE INDEX CONCURRENTLY, which then deadlocks with it.
HNSW_LOCK_POLL_SECONDS = 0.2

#: Candidates an index search examines (pgvector ``hnsw.ef_search``), unless more rows are wanted.
HNSW_EF_SEARCH = 100

#: The largest ``hnsw.ef_search`` pgvector accepts.
HNSW_EF_SEARCH_MAX = 1000
