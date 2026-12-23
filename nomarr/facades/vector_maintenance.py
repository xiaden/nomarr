"""Vector maintenance service for promote & rebuild operations."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from nomarr.persistence.db import Database
    from nomarr.services.config_svc import ConfigService

from nomarr.components.ml.onnx.ml_discovery_comp import discover_vector_backbones
from nomarr.workflows.platform.promote_and_rebuild_vectors_wf import (
    promote_and_rebuild_workflow,
)

logger = logging.getLogger(__name__)


class VectorMaintenanceFacade:
    """Service for vector maintenance operations.

    Coordinates promote & rebuild workflow and provides stats for monitoring.
    """

    def __init__(self, db: Database, models_dir: str, config_svc: ConfigService) -> None:
        """Initialize vector maintenance service.

        Args:
            db: Database instance
            models_dir: Path to ML models directory
            config_svc: Configuration service for dynamic settings

        """
        self.db = db
        self.models_dir = models_dir
        self._config_svc = config_svc

    def promote_and_rebuild(
        self,
        backbone_id: str,
    ) -> None:
        """Promote vectors from hot to cold and rebuild vector index.

        Args:
            backbone_id: Backbone identifier (e.g., "effnet", "yamnet")

        Raises:
            ValueError: If backbone not found or embed_dim cannot be determined
            RuntimeError: If hot not empty after drain

        """
        logger.info(f"Starting promote & rebuild: backbone={backbone_id}")

        try:
            promote_and_rebuild_workflow(
                db=self.db,
                backbone_id=backbone_id,
            )
            logger.info(f"Promote & rebuild completed: backbone={backbone_id}")
        except Exception as e:
            logger.error(
                f"Promote & rebuild failed: backbone={backbone_id}, error={e}",
                exc_info=True,
            )
            raise

    def get_hot_cold_stats(self, backbone_id: str) -> dict[str, int | bool]:
        """Get hot/cold statistics for a backbone.

        Args:
            backbone_id: Backbone identifier

        Returns:
            Dict with keys:
                - hot_count: Number of vectors in hot tier
                - cold_count: Number of vectors in cold tier
                - index_exists: Whether cold tier has vector index

        """
        stats = self.db.ml.get_embedding_stats(backbone_id, library_id=None)
        return {
            **stats,
            "index_exists": self.db.ml.has_vector_index(backbone_id),
        }

    def get_backbone_vector_stats(self) -> list[dict[str, str | int | bool]]:
        """Get per-backbone vector statistics.

        One row per discovered backbone. A backbone whose stats cannot be read
        fails the request rather than being left out, so the view never hides one.

        Returns:
            List of stats rows containing ``backbone_id``, ``hot_count``,
            ``cold_count``, and ``index_exists``.

        """
        stats: list[dict[str, str | int | bool]] = []
        for backbone_id in discover_vector_backbones(self.models_dir):
            backbone_stats = self.get_hot_cold_stats(backbone_id)
            stats.append(
                {
                    "backbone_id": backbone_id,
                    "hot_count": int(backbone_stats["hot_count"]),
                    "cold_count": int(backbone_stats["cold_count"]),
                    "index_exists": bool(backbone_stats["index_exists"]),
                }
            )
        return stats

    def rebuild_index(
        self,
        backbone_id: str,
    ) -> None:
        """Drop and rebuild the vector index without promoting hot vectors.

        Use this when cold is already fully populated. Faster than promote_and_rebuild when there is no
        pending hot data.

        Args:
            backbone_id: Backbone identifier (e.g., "effnet", "yamnet")

        Raises:
            ValueError: If backbone not found, cold tier missing,
                or embed_dim cannot be determined
            RuntimeError: If index creation fails

        """
        logger.info(f"Starting index rebuild: backbone={backbone_id}")

        try:
            self.db.ml.rebuild_vector_index(backbone_id)
            logger.info(f"Index rebuild completed: backbone={backbone_id}")
        except Exception as e:
            logger.error(
                f"Index rebuild failed: backbone={backbone_id}, error={e}",
                exc_info=True,
            )
            raise
