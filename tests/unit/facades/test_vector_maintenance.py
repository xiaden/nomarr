"""Vector statistics say per backbone whether its own search index exists."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from nomarr.facades.vector_maintenance import VectorMaintenanceFacade


@pytest.mark.spec("20261221-073412-vector-statistics-report-hot-and-cold-embedding-counts-per-backbone")
@pytest.mark.unit
def test_a_backbone_without_an_index_is_reported_as_such() -> None:
    db = MagicMock()
    db.ml.get_embedding_stats.return_value = {"hot_count": 0, "cold_count": 9}
    db.ml.has_vector_index.side_effect = {"effnet": True, "musicnn": False}.get
    facade = VectorMaintenanceFacade(db, "/models", MagicMock())
    with patch("nomarr.facades.vector_maintenance.discover_vector_backbones", return_value=["effnet", "musicnn"]):
        rows = facade.get_backbone_vector_stats()
    assert {row["backbone_id"]: row["index_exists"] for row in rows} == {"effnet": True, "musicnn": False}
