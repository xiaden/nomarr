"""Vector store maintenance operations.

Provides primitives for hot/cold vector store promotion and index rebuilding.
Never called during bootstrap (maintenance workflow only).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)


def drain_hot_to_cold(db: Database, backbone_id: str) -> int:
    """Drain hot embeddings to cold tier for a backbone via MlDb facade.

    Delegates to ``db.ml.index_backbone_embeddings`` which performs a single
    UPDATE to promote all hot-tier rows to cold for the given backbone.

    Args:
        db: Database handle.
        backbone_id: Backbone identifier.

    Returns:
        Number of rows drained from hot to cold.

    """
    return db.ml.index_backbone_embeddings(backbone_id)


def has_vector_index(db: Database, backbone_id: str) -> bool:
    """Check if the cold HNSW vector index exists.

    Args:
        db: Database handle.
        backbone_id: Backbone identifier.

    Returns:
        True if the cold HNSW index exists.

    """
    return db.ml.has_vector_index(backbone_id)


def backfill_genres(db: Database, backbone_id: str) -> int:
    """Backfill genres on cold embeddings that predate genre enrichment.

    Delegates to the MlDb facade, which populates genres from the song tags.

    Args:
        db: Database handle.
        backbone_id: Backbone identifier.

    Returns:
        Number of embeddings updated with genre data.

    """
    return db.ml.backfill_genres(backbone_id)
