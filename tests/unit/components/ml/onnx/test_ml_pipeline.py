"""The fused pipeline graph runs a song in blocks whose patches are exactly the song's patches.

ONNXPipelineModel cuts a song into blocks of _BACKBONE_BATCH_SIZE patches and hands each block the
waveform slice holding exactly those patches; with ``pad_last_block`` the last block is filled with
silence to full size and the extra outputs dropped. Joined, the blocks must give one output per
patch of the whole song, in order. The graph itself is replaced by a stand-in whose "embedding" of a
patch is the sample index the patch starts at, so any misalignment shows.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from nomarr.components.ml.audio.ml_preprocess_comp import extract_patches, get_params
from nomarr.components.ml.onnx.ml_pipeline import ONNXPipelineModel
from nomarr.components.ml.onnx.ml_pipeline_manifest import PipelineManifest, head_output_name
from nomarr.components.ml.onnx.ml_session_comp import _BACKBONE_BATCH_SIZE


def _model(backbone: str, *, pad: bool, calls: list[int]) -> ONNXPipelineModel:
    model = ONNXPipelineModel(PipelineManifest(backbone, "unused.onnx", ("h",), pad_last_block=pad))
    params = model.params
    hop = params.patch_hop * params.hop_length

    def fake_run(segment: np.ndarray) -> Any:
        n = model.patch_count(segment.size)
        calls.append(n)
        starts = segment[np.arange(n) * hop]  # the waveform holds each sample's own index
        return {
            "embeddings": starts[:, None].astype(np.float32),
            "loudness_db": starts.astype(np.float32),
            head_output_name("h"): starts[:, None].astype(np.float32),
        }

    model.run = fake_run  # type: ignore[method-assign]
    return model


def _expected_starts(backbone: str, samples: int) -> np.ndarray:
    """Start sample of every patch extract_patches cuts from a song of *samples* samples."""
    params = get_params(backbone)
    frames = (samples - params.n_fft) // params.hop_length + 1 if samples >= params.n_fft else 0
    count = extract_patches(np.zeros((max(frames, 0), params.n_mels)), params.patch_frames, params.patch_hop).shape[0]
    return np.arange(count) * params.patch_hop * params.hop_length


@pytest.mark.spec("20261222-034755-each-backbone-s-embeddings-are-computed-once-per-song-and-shared-by-its-")
@pytest.mark.unit
@pytest.mark.parametrize("backbone", ["effnet", "musicnn"])
@pytest.mark.parametrize("pad", [False, True])
@pytest.mark.parametrize("blocks", [0.4, 1.0, 2.7, 10.2])
@pytest.mark.proves("Embeddings are computed once per file, reused by every head of that backbone")
def test_blocks_join_into_exactly_the_songs_patches(backbone: str, pad: bool, blocks: float) -> None:
    params = get_params(backbone)
    patches = int(blocks * _BACKBONE_BATCH_SIZE)
    samples = (
        (patches - 1) * params.patch_hop * params.hop_length
        + (params.patch_frames - 1) * params.hop_length
        + params.n_fft
        + 123
    )
    calls: list[int] = []
    out = _model(backbone, pad=pad, calls=calls).run_song(np.arange(samples, dtype=np.float32))

    assert out is not None
    expected = _expected_starts(backbone, samples)
    assert np.array_equal(out.embeddings[:, 0], expected)
    assert np.array_equal(out.loudness_db, expected)
    assert np.array_equal(out.head_scores["h"][:, 0], expected)
    # Every call is a full block, except the last one when it is not padded.
    assert all(c == _BACKBONE_BATCH_SIZE for c in calls[:-1])
    assert calls[-1] == (_BACKBONE_BATCH_SIZE if pad else len(expected) - _BACKBONE_BATCH_SIZE * (len(calls) - 1))


@pytest.mark.spec("20261221-061018-nomarr-inference-uses-the-frozen-essentia-compatible-log-mel-model-front")
@pytest.mark.unit
@pytest.mark.proves("Audio too short to produce a patch yields no embedding")
def test_a_song_shorter_than_one_patch_gives_nothing() -> None:
    params = get_params("musicnn")
    calls: list[int] = []
    too_short = (params.patch_frames - 1) * params.hop_length + params.n_fft - 1
    assert _model("musicnn", pad=False, calls=calls).run_song(np.zeros(too_short, dtype=np.float32)) is None
    assert calls == []
