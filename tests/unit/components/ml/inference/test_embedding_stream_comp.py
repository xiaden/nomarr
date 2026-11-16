"""Building per-patch embedding streams for storage.

The stream holds per-patch embeddings (ADR-038, FP16) plus per-patch loudness so silence can be dropped later.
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
from nomarr.helpers.dataclasses.ml_embedding_stream_dataclass import EmbeddingStream

pytestmark = pytest.mark.unit


def test_patch_timing_matches_the_backbone_geometry() -> None:
    assert patch_timing("effnet") == pytest.approx((128 * 256 / 16000, 93 * 256 / 16000))
    assert patch_timing("musicnn") == pytest.approx((187 * 256 / 16000, 128 * 256 / 16000))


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


def test_round_trip_keeps_float16_precision() -> None:
    embeddings = np.random.default_rng(0).normal(size=(5, 1280)).astype(np.float32)
    stream = build_embedding_stream("effnet", embeddings, np.zeros(16000 * 8, dtype=np.float32))
    assert (stream.n_patches, stream.embed_dim) == (5, 1280)
    assert len(stream.embeddings) == 5 * 1280 * 2
    assert np.allclose(stream_embeddings(stream), embeddings, rtol=1e-3, atol=1e-3)


def test_mismatched_payloads_are_rejected() -> None:
    with pytest.raises(ValueError):
        EmbeddingStream("effnet", 2, 3, 2.0, 1.5, embeddings=b"\x00" * 10, loudness_db=b"\x00" * 4)
    with pytest.raises(ValueError):
        EmbeddingStream("effnet", 2, 3, 2.0, 1.5, embeddings=b"\x00" * 12, loudness_db=b"\x00" * 2)
