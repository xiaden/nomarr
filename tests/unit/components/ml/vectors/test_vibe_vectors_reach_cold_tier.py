"""A vibe vector a worker made during analysis is promoted to the searchable tier without the backfill."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.ml.vectors.ml_vector_idle_promotion_comp import list_hot_vector_targets

SPEC = "20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c"
DISCOVERY = "nomarr.components.ml.onnx.ml_discovery_comp"


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_vibe_with_hot_vectors_is_an_idle_promotion_target_when_its_model_is_installed() -> None:
    """Analysis writes hot vibe vectors (process_file_wf); idle promotion lists ``vibe`` through real discovery."""
    db = MagicMock()
    db.ml.get_embedding_stats.side_effect = lambda backbone: {
        "hot_count": 5 if backbone == "vibe" else 0,
        "cold_count": 0,
    }
    with (
        patch(f"{DISCOVERY}.discover_backbones", return_value=["effnet"]),
        patch("nomarr.components.ml.text_search.ml_vibe_text_comp.find_vibe_model", return_value=object()),
    ):
        assert list_hot_vector_targets(db, "/models") == ["vibe"]


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_vibe_is_not_a_target_when_its_model_is_not_installed() -> None:
    """Without the model there is no vibe backbone to promote."""
    db = MagicMock()
    db.ml.get_embedding_stats.return_value = {"hot_count": 5, "cold_count": 0}
    with (
        patch(f"{DISCOVERY}.discover_backbones", return_value=[]),
        patch("nomarr.components.ml.text_search.ml_vibe_text_comp.find_vibe_model", return_value=None),
    ):
        assert list_hot_vector_targets(db, "/models") == []
