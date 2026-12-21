"""Tests for ``nomarr.facades.vector_maintenance``."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from nomarr.facades.vector_maintenance import VectorMaintenanceFacade


def _make_service(db: MagicMock | None = None, models_dir: str = "/models") -> VectorMaintenanceFacade:
    """Build a minimal VectorMaintenanceFacade for tests."""
    return VectorMaintenanceFacade(
        db=db or MagicMock(),
        models_dir=models_dir,
        config_svc=MagicMock(),
    )


class TestGetBackboneVectorStats:
    """Tests for ``VectorMaintenanceFacade.get_backbone_vector_stats``."""

    @pytest.mark.spec("20261221-102103-the-vector-maintenance-view-lists-every-discovered-backbone-and-skips-on")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_stats_row_for_each_backbone(self) -> None:
        """Successful backbone stats should be normalized into response rows."""
        mock_db = MagicMock()
        service = _make_service(mock_db)

        with (
            patch(
                "nomarr.facades.vector_maintenance.discover_backbones",
                return_value=["effnet"],
            ),
            patch.object(
                service,
                "get_hot_cold_stats",
                new_callable=MagicMock,
                return_value={"hot_count": 5, "cold_count": 100, "index_exists": True},
            ) as mock_get_hot_cold_stats,
        ):
            result = service.get_backbone_vector_stats()

        assert result == [
            {
                "backbone_id": "effnet",
                "hot_count": 5,
                "cold_count": 100,
                "index_exists": True,
            }
        ]
        mock_get_hot_cold_stats.assert_called_once_with("effnet", library=None)

    @pytest.mark.spec("20261221-102103-the-vector-maintenance-view-lists-every-discovered-backbone-and-skips-on")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_skips_backbones_that_fail_stats_lookup(self) -> None:
        """Backbones with stats errors should be skipped instead of failing the whole request."""
        mock_db = MagicMock()
        service = _make_service(mock_db)

        with (
            patch(
                "nomarr.facades.vector_maintenance.discover_backbones",
                return_value=["broken", "effnet"],
            ),
            patch.object(
                service,
                "get_hot_cold_stats",
                new_callable=MagicMock,
                side_effect=[RuntimeError("boom"), {"hot_count": 1, "cold_count": 2, "index_exists": False}],
            ) as mock_get_hot_cold_stats,
        ):
            result = service.get_backbone_vector_stats()

        assert result == [
            {
                "backbone_id": "effnet",
                "hot_count": 1,
                "cold_count": 2,
                "index_exists": False,
            }
        ]
        assert mock_get_hot_cold_stats.call_count == 2
