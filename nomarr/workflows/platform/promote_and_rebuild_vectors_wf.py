"""Promote and rebuild vectors workflow.

Orchestrates hot → cold vector promotion with index rebuild. Prevents OOM
during active ML processing by deferring expensive HNSW maintenance to
scheduled maintenance windows.

Never runs during bootstrap (maintenance workflow only).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)


def promote_and_rebuild_workflow(
    db: Database,
    backbone_id: str,
) -> None:
    """Promote vectors from hot to cold and rebuild vector index.

    Convergent + idempotent: delegates all hot/cold mechanics to the persistence
    layer. Returns early if hot is already empty and cold has an index.
    Vector indexes are per-backbone (no library_key needed).

    Args:
        db: Database instance.
        backbone_id: Backbone identifier (e.g., "discogs_effnet").

    Raises:
        RuntimeError: If hot not empty after drain (completeness check fails).

    """
    logger.info("[promote & rebuild] Starting for backbone: %s", backbone_id)

    drained = db.ml.index_backbone_embeddings(backbone_id)
    if drained == 0:
        logger.info("[promote & rebuild] Hot empty and cold indexed — nothing to do")
    else:
        logger.info(
            "[promote & rebuild] Drained %d documents and rebuilt index for %s",
            drained,
            backbone_id,
        )

    logger.info(
        "[promote & rebuild] Completed successfully for %s",
        backbone_id,
    )
