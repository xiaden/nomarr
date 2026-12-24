"""Tests for ``nomarr.components.ml.audio.ml_chromaprint_comp``."""

from __future__ import annotations

from unittest.mock import patch

import numpy as np
import pytest

from nomarr.components.ml.audio.ml_chromaprint_comp import compute_chromaprint

SAMPLE_RATE = 16_000


def _sine_wave(duration_seconds: float, frequency: float = 440.0) -> np.ndarray:
    """Generate a synthetic mono sine wave as float32."""
    n_samples = int(SAMPLE_RATE * duration_seconds)
    t = np.arange(n_samples, dtype=np.float32) / SAMPLE_RATE
    wave: np.ndarray = np.sin(2.0 * np.pi * frequency * t, dtype=np.float32)  # type: ignore[no-any-return]
    return wave


@pytest.mark.unit
class TestComputeChromaprint:
    """Tests for ``compute_chromaprint``."""

    @pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
    @pytest.mark.mocked
    @pytest.mark.proves("failure to compute one (an empty result) skips move detection for that file")
    def test_compute_chromaprint_fallback_on_error(self) -> None:
        """When Chromaprint library raises, the function should return an empty string."""
        waveform = _sine_wave(duration_seconds=5.0)
        with patch(
            "nomarr.components.ml.audio.ml_chromaprint_comp.acoustid.fingerprint",
            side_effect=RuntimeError("simulated Chromaprint failure"),
        ):
            result = compute_chromaprint(waveform, SAMPLE_RATE)
        assert result == ""
