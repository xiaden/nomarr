"""Build settings of the per-backbone cold-tier HNSW indexes."""

from __future__ import annotations

#: PostgreSQL maintenance_work_mem for an HNSW build or rebuild, so construction stays in RAM.
HNSW_BUILD_MEMORY = "2GB"
