"""Query-time width of pgvector HNSW searches."""

from __future__ import annotations

from nomarr.helpers.constants.vector_index import HNSW_EF_SEARCH, HNSW_EF_SEARCH_MAX


def get_ef_search_for_limit(limit: int) -> int:
    """``ef_search`` for a query that wants *limit* rows: the default width, never below *limit*, never above 1000.

    pgvector's HNSW scan returns at most ``ef_search`` rows per index scan, so a limit above the width needs a
    wider one; 1000 is the largest value pgvector accepts.
    """
    return min(max(HNSW_EF_SEARCH, int(limit)), HNSW_EF_SEARCH_MAX)
