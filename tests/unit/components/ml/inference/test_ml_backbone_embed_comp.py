"""Tests for ``nomarr.components.ml.inference.ml_backbone_embed_comp``."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from nomarr.components.ml.audio.ml_preprocess_comp import get_params
from nomarr.components.ml.inference import ml_backbone_embed_comp
from nomarr.components.ml.inference.ml_backbone_embed_comp import compute_backbone_embeddings
from nomarr.helpers.exceptions import AudioTooShortError

_MEL = np.zeros((300, 96), dtype=np.float32)


@pytest.fixture(autouse=True)
def _stub_spectrogram():
    """Essentia lives only in the image; the spectrogram itself is not under test here."""
    with patch.object(ml_backbone_embed_comp, "compute_log_mel", return_value=_MEL) as stub:
        yield stub


@pytest.fixture(autouse=True)
def _own_pool():
    """The shared pool closes for good when a worker ends, and worker tests run in this process too."""
    with ThreadPoolExecutor(max_workers=2) as pool, patch.object(ml_backbone_embed_comp, "_BACKBONE_POOL", pool):
        yield


def _make_model_mock(embedding: np.ndarray, backbone: str = "effnet") -> MagicMock:
    """Create a mock backbone model that returns the given embedding."""
    model = MagicMock()
    model.run.return_value = embedding
    model.preprocess_params = get_params(backbone)
    return model


@pytest.mark.unit
class TestComputeBackboneEmbeddings:
    @pytest.mark.spec("20261222-034755-a-failure-is-recorded-against-the-song-backbone-or-head-that-failed-and-")
    @pytest.mark.proves(
        "the failure is recorded against what failed and the other backbones, heads and songs still run"
    )
    def test_backbone_error_is_recorded_in_errors(self) -> None:
        """Error from one backbone is recorded in errors dict, not raised."""
        failing_model = MagicMock()
        failing_model.run.side_effect = RuntimeError("session not loaded")

        working_embedding = np.array([[1.0, 2.0]], dtype=np.float32)
        working_model = _make_model_mock(working_embedding)

        cache = MagicMock()
        cache.backbones = {"failing": failing_model, "working": working_model}

        heads_by_backbone = {"failing": [MagicMock()], "working": [MagicMock()]}
        waveform = np.array([0.1, 0.2, 0.3], dtype=np.float32)

        result = compute_backbone_embeddings(cache, heads_by_backbone, waveform)

        assert "failing" in result.errors
        assert "session not loaded" in result.errors["failing"]
        # Working backbone should still succeed
        successful_backbones = {e.backbone for e in result.embeddings}
        assert "working" in successful_backbones

    @pytest.mark.spec("20261221-061018-nomarr-inference-uses-the-frozen-essentia-compatible-log-mel-model-front")
    @pytest.mark.proves("Audio too short to produce a patch yields no embedding, the song's heads are reported skipped")
    @pytest.mark.parametrize("backbones", [["effnet"], ["effnet", "musicnn"]])
    def test_audio_too_short_is_not_an_error(self, backbones: list[str]) -> None:
        """One backbone runs in line, two run in the pool; both tell a short song from a failed model."""
        cache = MagicMock()
        cache.backbones = {name: _make_model_mock(np.empty(0), name) for name in backbones}
        for model in cache.backbones.values():
            model.run.side_effect = AudioTooShortError("no patches")

        result = compute_backbone_embeddings(cache, {name: [] for name in backbones}, np.zeros(10, dtype=np.float32))

        assert result.too_short == dict.fromkeys(backbones, "no patches")
        assert result.errors == {}
