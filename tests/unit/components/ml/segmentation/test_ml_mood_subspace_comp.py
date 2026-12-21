"""Mood mixes: the extracted head weights, the medoid choice and the cached index.

Proves the requirements that a mood mix rests on:
- the shipped ``mood_head_weights.npz`` reproduces each ONNX mood head's probabilities (the runtime has no
  ``onnx`` package, so a drifted file would silently change every mix) and is what the extraction script writes;
- a song's medoid is the patch with the largest summed cosine similarity to all its patches, never an average;
- the index round-trips uncompressed and loads memory-mapped, and ranks by cosine of the seed's medoid.

"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pytest

from nomarr.components.ml.segmentation.ml_mood_subspace_comp import (
    MOODS,
    MoodHead,
    MoodSubspaceIndex,
    load_mood_heads,
    load_mood_subspace_index,
    medoid_unit,
    save_mood_subspace_index,
    song_medoids,
)
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity

ROOT = Path(__file__).resolve().parents[5]
# The checkout keeps the models in build_resources/models; the image ships them
# at /app/models, where the image's test stage runs these against what ships.
MODELS = next(p for p in (ROOT / "build_resources" / "models", ROOT / "models") if p.is_dir())
HEADS = MODELS / "musicnn/heads/softmax"
HEAD_FILES = {
    "happy": "mood_happy-msd-musicnn-1.onnx",
    "sad": "mood_sad-msd-musicnn-1.onnx",
    "aggressive": "mood_aggressive-msd-musicnn-1.onnx",
    "relaxed": "mood_relaxed-msd-musicnn-1.onnx",
    "party": "mood_party-msd-musicnn-1.onnx",
    "danceable": "danceability-msd-musicnn-1.onnx",
}


def _song(n: int) -> SongIdentity:
    return SongIdentity(library=LibraryIdentity(library_uuid="lib"), normalized_path=f"s{n}.flac")


@pytest.mark.spec("20261221-073411-the-shipped-mood-head-weights-reproduce-the-onnx-mood-heads")
@pytest.mark.unit
@pytest.mark.parametrize("mood", MOODS)
def test_extracted_weights_reproduce_the_onnx_heads(mood: str) -> None:
    onnxruntime = pytest.importorskip("onnxruntime")
    session = onnxruntime.InferenceSession(str(HEADS / HEAD_FILES[mood]), providers=["CPUExecutionProvider"])
    rng = np.random.default_rng(7)
    embeddings = rng.normal(0.0, 1.0, size=(5, 200)).astype(np.float32)

    expected = session.run(None, {"embeddings": embeddings})[0]
    actual = load_mood_heads(HEADS / "mood_head_weights.npz")[mood].probabilities(embeddings)

    np.testing.assert_allclose(actual, expected, atol=1e-4)


@pytest.mark.spec("20261221-073411-the-shipped-mood-head-weights-reproduce-the-onnx-mood-heads")
@pytest.mark.unit
@pytest.mark.checkout_only
def test_the_extraction_script_writes_the_shipped_weights(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location(
        "extract_mood_head_weights", ROOT / "scripts/tools/extract_mood_head_weights.py"
    )
    assert spec is not None and spec.loader is not None
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    for name in HEAD_FILES.values():
        (tmp_path / name).write_bytes((HEADS / name).read_bytes())

    written = script.extract(tmp_path)

    with np.load(written) as fresh, np.load(HEADS / "mood_head_weights.npz") as shipped:
        assert sorted(fresh.files) == sorted(shipped.files)
        for key in shipped.files:
            np.testing.assert_array_equal(fresh[key], shipped[key])


@pytest.mark.spec("20261221-061020-mood-mixes-rank-mood-carriers-by-the-similarity-of-their-mood-head-contr")
@pytest.mark.unit
def test_the_medoid_is_the_patch_most_similar_to_all_the_others() -> None:
    # Hand-built contributions: three patches lean the same way, one points elsewhere, one is silent-ish (zero).
    c = np.zeros((5, 100), dtype=np.float32)
    c[0, 0], c[0, 1] = 1.0, 0.2
    c[1, 0], c[1, 1] = 1.0, 0.0  # in the middle of the cluster
    c[2, 0], c[2, 1] = 1.0, -0.2
    c[3, 50] = 5.0  # an outlier, however large
    # c[4] stays zero

    medoid = medoid_unit(c)

    assert np.linalg.norm(medoid) == pytest.approx(1.0)
    np.testing.assert_allclose(
        medoid[:2], [1.0, 0.0], atol=1e-6
    )  # patch 1, normalised: not a mean, not the loud outlier


@pytest.mark.spec("20261221-061020-mood-mixes-rank-mood-carriers-by-the-similarity-of-their-mood-head-contr")
@pytest.mark.unit
def test_a_medoid_is_one_of_the_patches_never_an_average() -> None:
    rng = np.random.default_rng(3)
    c = rng.normal(size=(12, 100)).astype(np.float32)
    units = c / np.linalg.norm(c, axis=1, keepdims=True)

    medoid = medoid_unit(c)

    assert any(np.allclose(medoid, u, atol=1e-6) for u in units)


@pytest.mark.spec("20261221-061020-mood-mixes-rank-mood-carriers-by-the-similarity-of-their-mood-head-contr")
@pytest.mark.unit
def test_contributions_are_hidden_activation_times_the_mood_minus_not_mood_weights() -> None:
    w1 = np.zeros((200, 100), dtype=np.float32)
    w1[:100] = np.eye(100, dtype=np.float32)
    w2 = np.zeros((100, 2), dtype=np.float32)
    w2[:, 1] = 2.0  # class 1 is the mood
    w2[:, 0] = 0.5
    head = MoodHead(w1=w1, b1=np.zeros(100, np.float32), w2=w2, b2=np.zeros(2, np.float32), mood_class=1)
    e = np.zeros((1, 200), dtype=np.float32)
    e[0, 3], e[0, 4] = 2.0, -1.0  # the negative one is cut by the ReLU

    c = head.contributions(e)

    assert c[0, 3] == pytest.approx(2.0 * 1.5)
    assert c[0, 4] == 0.0


@pytest.mark.spec("20261221-061020-mood-mixes-rank-mood-carriers-by-the-similarity-of-their-mood-head-contr")
@pytest.mark.unit
def test_song_medoids_gives_one_unit_vector_per_mood() -> None:
    heads = load_mood_heads(HEADS / "mood_head_weights.npz")
    e = np.random.default_rng(1).normal(size=(9, 200)).astype(np.float32)

    medoids = song_medoids(e, heads)

    assert medoids.shape == (len(MOODS), 100)
    norms = np.linalg.norm(medoids, axis=1)
    assert np.all((np.isclose(norms, 1.0, atol=1e-5)) | (norms == 0.0))


@pytest.mark.spec("20261221-061020-mood-mixes-rank-mood-carriers-by-the-similarity-of-their-mood-head-contr")
@pytest.mark.unit
def test_the_index_loads_memory_mapped_and_ranks_by_cosine(tmp_path: Path) -> None:
    keys = [_song(i) for i in range(3)]
    medoids = np.zeros((3, len(MOODS), 100), dtype=np.float16)
    col = MOODS.index("happy")
    medoids[0, col, 0] = 1.0
    medoids[1, col, 0], medoids[1, col, 1] = 0.6, 0.8
    medoids[2, col, 1] = 1.0
    path = tmp_path / "mood-subspace-musicnn.npz"

    save_mood_subspace_index(path, keys, medoids)
    index = load_mood_subspace_index(path)

    assert isinstance(index, MoodSubspaceIndex)
    assert isinstance(index.medoids, np.memmap)
    assert index.keys == keys and index.position[keys[2]] == 2
    np.testing.assert_allclose(index.scores(0, "happy"), [1.0, 0.6, 0.0], atol=1e-3)


@pytest.mark.spec("20261221-061020-mood-mixes-rank-mood-carriers-by-the-similarity-of-their-mood-head-contr")
@pytest.mark.unit
def test_the_build_reads_audible_patches_only_one_song_at_a_time(monkeypatch: pytest.MonkeyPatch) -> None:
    from unittest.mock import MagicMock

    from nomarr.components.ml.segmentation import ml_mood_subspace_comp as comp

    rng = np.random.default_rng(5)
    loud = rng.normal(size=(6, 200)).astype(np.float32)
    silent = rng.normal(size=(4, 200)).astype(np.float32) * 100  # would dominate any medoid if it were counted
    streams = {
        "a.flac": (np.concatenate([loud, silent]), np.r_[np.full(6, -20.0), np.full(4, -110.0)]),
        "gone.flac": None,
    }
    songs = [_song(0), _song(1), _song(2)]
    songs[0] = SongIdentity(library=LibraryIdentity(library_uuid="lib"), normalized_path="a.flac")
    songs[1] = SongIdentity(library=LibraryIdentity(library_uuid="lib"), normalized_path="gone.flac")  # no stream
    songs[2] = SongIdentity(library=LibraryIdentity(library_uuid="lib"), normalized_path="a.flac")  # same data again
    db = MagicMock()
    db.ml.get_embedding_stream.side_effect = lambda song, _backbone: streams[song.normalized_path]
    monkeypatch.setattr(comp, "processed_songs", lambda _db: songs)
    monkeypatch.setattr(comp, "stream_embeddings", lambda stream: stream[0])
    monkeypatch.setattr(comp, "stream_loudness_db", lambda stream: stream[1])
    monkeypatch.setattr(comp, "weights_file", lambda _models: HEADS / "mood_head_weights.npz")

    keys, medoids = comp.build_mood_subspace_index(db, "unused")

    assert [k.normalized_path for k in keys] == ["a.flac", "a.flac"]
    assert medoids.shape == (2, len(MOODS), 100) and medoids.dtype == np.float16
    expected = song_medoids(loud, load_mood_heads(HEADS / "mood_head_weights.npz"))
    np.testing.assert_allclose(medoids[0].astype(np.float32), expected, atol=1e-3)
