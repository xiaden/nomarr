"""Unit tests for CalibrationRepo."""

from __future__ import annotations

import pytest
from sqlalchemy import insert

from nomarr.persistence.database.calibration_repo import CalibrationRepo
from nomarr.persistence.models.ml_model import MlModel


def _insert_model(session, model_id: str = "cal_model") -> str:
    """Insert a model row and return its id."""
    stmt = (
        insert(MlModel)
        .values(
            id=model_id,
            model_type="genre",
            backbone_id="bb_1",
            enabled=1,
            created_at=1000,
            updated_at=1000,
        )
        .returning(MlModel.id)
    )
    result = session.execute(stmt)
    return str(result.scalar_one())


@pytest.mark.unit
@pytest.mark.integration
@pytest.mark.requires_database
class TestCalibrationRepo:
    """Tests for CalibrationRepo CRUD and query methods."""

    @pytest.mark.spec("20261221-073411-calibration-rescales-a-raw-score-linearly-between-p5-and-p95")
    @pytest.mark.proves("Each label of each head has its own pair of percentiles.")
    def test_set_state_update_3part_identity_only_updates_matching_row(self, pg_session) -> None:
        """set_state should update only the row matching the full (model, head, label) identity."""
        _insert_model(pg_session, "us_multi")
        repo = CalibrationRepo(pg_session)
        repo.set_state("us_multi", {"head_name": "head", "label": "pop", "v": 1})
        repo.set_state("us_multi", {"head_name": "head", "label": "rock", "v": 2})

        updated = repo.set_state("us_multi", {"head_name": "head", "label": "pop", "v": 99})
        assert updated["state_data"]["v"] == 99
        assert updated["state_data"]["label"] == "pop"

        other = repo.get_state_by_identity("us_multi", "head", "rock")
        assert other is not None
        assert other["state_data"]["v"] == 2  # untouched
