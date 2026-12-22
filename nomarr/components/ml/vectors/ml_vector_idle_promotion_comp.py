"""Idle vector promotion: enumerate hot vector targets."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from nomarr.components.ml.onnx.ml_discovery_comp import discover_backbones

if TYPE_CHECKING:
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)


def list_hot_vector_targets(db: Database, models_dir: str) -> list[str]:
    """Find backbone IDs with pending hot vectors.

    Enumerates backbones from the filesystem and checks each for a
    non-empty hot collection.

    Args:
        db: Database instance.
        models_dir: Root directory containing model folders.

    Returns:
        List of backbone IDs where the hot collection exists and has at
        least one document.

    """
    backbones = discover_backbones(models_dir)
    if not backbones:
        return []

    targets: list[str] = []
    for backbone_id in backbones:
        stats = db.ml.get_embedding_stats(backbone_id)
        if int(stats["hot_count"]) > 0:
            targets.append(backbone_id)

    return targets
