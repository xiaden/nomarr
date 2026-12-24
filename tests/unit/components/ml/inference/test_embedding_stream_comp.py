"""Building per-patch embedding streams for storage.

The stream holds per-patch embeddings (ADR-038, FP16) plus per-patch loudness so silence can be
dropped later.
"""

from __future__ import annotations

import numpy as np
import pytest

from nomarr.components.ml.inference.ml_embedding_stream_comp import (
    build_embedding_stream,
    patch_loudness_db,
    patch_timing,
    stream_embeddings,
)

pytestmark = pytest.mark.unit


@pytest.mark.spec("20261221-061018-nomarr-inference-uses-the-frozen-essentia-compatible-log-mel-model-front")
@pytest.mark.spec("20261221-061019-ml-inference-persistence-atomically-replaces-canonical-output-streams-an")
@pytest.mark.proves("respectively 128-frame/93-frame-hop and 187-frame/128-frame-hop patches")
def test_patch_timing_matches_the_backbone_geometry() -> None:
    assert patch_timing("effnet") == pytest.approx((128 * 256 / 16000, 93 * 256 / 16000))
    assert patch_timing("musicnn") == pytest.approx((187 * 256 / 16000, 128 * 256 / 16000))


@pytest.mark.spec("20261223-075510-a-song-s-embedding-stream-stores-float16-embeddings-with-per-patch-loudn")
@pytest.mark.proves("a silent patch reads exactly -120 dB and an audible one reads its true level")
def test_silent_patches_read_as_silence() -> None:
    sr = 16000
    tone = 0.5 * np.sin(2 * np.pi * 440 * np.arange(sr * 10) / sr)
    waveform = np.concatenate([tone, np.zeros(sr * 10)]).astype(np.float32)
    patch_seconds, hop_seconds = patch_timing("effnet")
    n_patches = int((20 - patch_seconds) // hop_seconds) + 1
    levels = patch_loudness_db(waveform, "effnet", n_patches)
    assert levels[0] == pytest.approx(20 * np.log10(0.5 / np.sqrt(2)), abs=0.5)
    assert levels[-1] == -120.0
    starts = np.arange(n_patches) * hop_seconds
    assert np.all(levels[starts + patch_seconds <= 10] > -10)
    assert np.all(levels[starts >= 10] == -120.0)


@pytest.mark.spec("20261223-075510-a-song-s-embedding-stream-stores-float16-embeddings-with-per-patch-loudn")
@pytest.mark.proves("keeps each embedding at float16 precision (1e-3 round trip)")
def test_round_trip_keeps_float16_precision() -> None:
    embeddings = np.random.default_rng(0).normal(size=(5, 1280)).astype(np.float32)
    stream = build_embedding_stream("effnet", embeddings, np.zeros(16000 * 8, dtype=np.float32))
    assert (stream.n_patches, stream.embed_dim) == (5, 1280)
    assert len(stream.embeddings) == 5 * 1280 * 2
    assert np.allclose(stream_embeddings(stream), embeddings, rtol=1e-3, atol=1e-3)
