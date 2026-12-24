"""Per-patch embedding streams are stored with each analysis and read back intact.

ADR-038: the per-patch stream is the source of truth, stored in FP16. Per-patch loudness is kept so
silence can be decided at segmentation time.
"""

from __future__ import annotations

import numpy as np
import pytest

from nomarr.components.ml.inference.ml_embedding_stream_comp import (
    build_embedding_stream,
    stream_embeddings,
    stream_loudness_db,
)

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


def _stream(backbone: str, n_patches: int, seed: int):
    rng = np.random.default_rng(seed)
    embeddings = rng.normal(size=(n_patches, 8)).astype(np.float32)
    waveform = rng.normal(scale=0.1, size=16000 * 20).astype(np.float32)
    return embeddings, build_embedding_stream(backbone, embeddings, waveform)


@pytest.mark.spec("20261223-075510-a-song-s-embedding-stream-stores-float16-embeddings-with-per-patch-loudn")
@pytest.mark.proves("A song's embeddings are stored as float16, with the loudness of each patch beside them")
def test_stream_is_stored_with_the_inference_results_and_reads_back(db, seed_data) -> None:
    song = seed_data["song_identities"][0]
    embeddings, stream = _stream("effnet", 6, seed=1)

    db.ml.replace_song_inference_results(song, "effnet", vectors=[], output_streams=[], embedding_stream=stream)

    stored = db.ml.get_embedding_stream(song, "effnet")
    assert stored == stream
    assert np.allclose(stream_embeddings(stored), embeddings, atol=1e-2)
    assert stream_loudness_db(stored).shape == (6,)


@pytest.mark.spec("20261221-061019-ml-inference-persistence-atomically-replaces-canonical-output-streams-an")
@pytest.mark.proves("Saving a song's results replaces only the backbone that ran")
def test_reanalysis_replaces_one_backbone_and_keeps_the_other(db, seed_data) -> None:
    song = seed_data["song_identities"][0]
    _, effnet_old = _stream("effnet", 6, seed=1)
    _, musicnn = _stream("musicnn", 4, seed=2)
    _, effnet_new = _stream("effnet", 7, seed=3)
    for backbone, stream in (("effnet", effnet_old), ("musicnn", musicnn), ("effnet", effnet_new)):
        db.ml.replace_song_inference_results(song, backbone, vectors=[], output_streams=[], embedding_stream=stream)

    assert db.ml.get_embedding_stream(song, "effnet") == effnet_new
    assert db.ml.get_embedding_stream(song, "musicnn") == musicnn
