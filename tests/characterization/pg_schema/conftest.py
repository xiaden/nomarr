"""PostgreSQL-only schema tests (pgvector, HNSW, pg_trgm, FK cascades) on the real container."""

from __future__ import annotations

import pytest


@pytest.fixture()
def pg_session(inference_session):
    """Per-test rolled-back session on the migrated PostgreSQL container."""
    return inference_session
