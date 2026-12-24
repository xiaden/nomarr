"""The shipped log-mel graph computes what compute_log_mel computes.

Existing embeddings and calibration came from the CPU spectrogram, so the GPU graph must reproduce
it. This runs the shipped graph on the CPU provider (no GPU needed) against compute_log_mel on
real-shaped audio, and fails if the spectrogram settings change without the graph being rebuilt
(scripts/tools/build_mel_frontend.py).

Runs only where Essentia is installed (the container images): the window and filterbank
are read from it.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("essentia")

from nomarr.components.ml.audio.ml_mel_frontend_comp import BLOCK_FRAMES, MelFrontend
from nomarr.components.ml.audio.ml_preprocess_comp import compute_log_mel, get_params, mel_frontend_name

_ROOT = Path(__file__).resolve().parents[5]
# The checkout keeps the models in build_resources/models; the image ships them
# at /app/models, where the image's test stage runs these against what ships.
_MODELS = next(p for p in (_ROOT / "build_resources" / "models", _ROOT / "models") if p.is_dir())
FRONTEND = _MODELS / "frontend"


def _audio(seconds: float) -> np.ndarray:
    """Tones, a sweep and noise: a spectrum with peaks, slopes and quiet bins."""
    rate = 16000
    t = np.arange(int(seconds * rate)) / rate
    rng = np.random.default_rng(0)
    signal = 0.3 * np.sin(2 * np.pi * 440 * t) + 0.2 * np.sin(2 * np.pi * (200 + 400 * t) * t)
    return (signal + 0.05 * rng.standard_normal(t.size)).astype(np.float32)


@pytest.mark.spec("20261221-061018-nomarr-inference-uses-the-frozen-essentia-compatible-log-mel-model-front")
@pytest.mark.proves("The audio frontend reproduces Essentia's exactly and is not tuned")
@pytest.mark.unit
@pytest.mark.requires_essentia
@pytest.mark.parametrize("backbone", ["effnet", "musicnn"])
def test_the_graph_matches_the_cpu_spectrogram(backbone: str) -> None:
    params = get_params(backbone)
    path = FRONTEND / mel_frontend_name(params)
    assert path.exists(), f"no graph for {backbone}'s spectrogram settings: rebuild with build_mel_frontend.py"
    frontend = MelFrontend(str(path), params, require_gpu=False)
    # Long enough to span two blocks, so the block seams are checked too.
    audio = _audio((BLOCK_FRAMES + 500) * params.hop_length / params.sample_rate)

    expected = compute_log_mel(audio, params)
    actual = frontend.log_mel(audio)

    assert actual.shape == expected.shape
    assert np.max(np.abs(actual - expected)) < 1e-3  # float32 rounding of a DFT; values reach ~7


@pytest.mark.spec("20261221-061018-nomarr-inference-uses-the-frozen-essentia-compatible-log-mel-model-front")
@pytest.mark.proves("Audio too short to produce a patch yields no embedding")
@pytest.mark.unit
@pytest.mark.requires_essentia
def test_too_short_audio_gives_no_frames() -> None:
    params = get_params("effnet")
    frontend = MelFrontend(str(FRONTEND / mel_frontend_name(params)), params, require_gpu=False)
    assert frontend.log_mel(np.zeros(params.n_fft - 1, dtype=np.float32)).shape == (0, params.n_mels)
