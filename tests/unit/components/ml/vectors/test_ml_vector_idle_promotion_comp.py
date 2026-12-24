"""Unit tests for ml_vector_idle_promotion_comp."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

ML_IDLE_PROMOTION_MODULE = "nomarr.components.ml.vectors.ml_vector_idle_promotion_comp"


@pytest.mark.unit
class TestListHotVectorTargets:
    """Tests for list_hot_vector_targets."""

    @pytest.mark.spec("20261221-073411-idle-vector-promotion-runs-one-promotion-per-backbone-at-a-time-under-a-")
    @patch(f"{ML_IDLE_PROMOTION_MODULE}.discover_vector_backbones")
    @pytest.mark.proves("Idle workers promote hot vectors for each backbone that has them")
    def test_filters_out_backbones_with_no_hot_vectors(self, mock_discover: MagicMock) -> None:
        """Backbones with zero or missing hot collections are excluded."""
        from nomarr.components.ml.vectors.ml_vector_idle_promotion_comp import (
            list_hot_vector_targets,
        )

        mock_discover.return_value = ["effnet", "yamnet", "musicnn"]

        db = MagicMock()

        def get_embedding_stats(backbone_id: str) -> dict:
            counts = {"effnet": 0, "yamnet": 5}
            hot = counts.get(backbone_id, 0)
            return {
                "hot_count": hot,
                "cold_count": 0,
                "index_exists": False,
            }

        db.ml.get_embedding_stats.side_effect = get_embedding_stats

        result = list_hot_vector_targets(db, "/models")

        assert result == ["yamnet"]
