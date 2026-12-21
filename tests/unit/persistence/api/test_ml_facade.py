"""Unit tests for MlDb facade vector index management methods."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.persistence.api.ml import MlDb


def _make_ml_db() -> MlDb:
    """Build an MlDb with mocked repos for unit testing."""
    mock_vector_repo = MagicMock()
    mock_model_repo = MagicMock()
    mock_calibration_repo = MagicMock()
    return MlDb(
        session=MagicMock(),
        vector_repo=mock_vector_repo,
        model_repo=mock_model_repo,
        calibration_repo=mock_calibration_repo,
        ml_inference_repo=MagicMock(),
    )


@pytest.mark.spec("20261221-061019-persistence-callers-use-intent-sub-facades-and-domain-shaped-contracts")
@pytest.mark.unit
def test_facade_aggregate_intent_without_transaction_api() -> None:
    """MlDb exposes the single aggregate intent and no facade transaction API."""
    ml_db = _make_ml_db()

    assert hasattr(ml_db, "replace_song_inference_results")
    assert not hasattr(ml_db, "replace_output_streams_for_song")
    assert not hasattr(ml_db, "replace_song_vectors")
    assert not hasattr(ml_db, "transaction")
    assert not hasattr(ml_db, "_require_transaction")
