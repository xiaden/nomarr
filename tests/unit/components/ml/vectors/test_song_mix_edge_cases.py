"""Song path and alchemy edge cases: storage-precision cancellation, opposite ends, smoothing that gets worse, ef_search.

"""

from __future__ import annotations

import numpy as np
import pytest

from nomarr.components.ml.vectors import ml_song_path_comp
from nomarr.components.ml.vectors.ml_song_alchemy_comp import AlchemyCancelledError, alchemy_target
from nomarr.components.ml.vectors.ml_song_path_comp import (
    PathSong,
    SongPathError,
    build_song_path,
    step_distance_spread,
)
from nomarr.components.ml.vectors.ml_vector_math_comp import OppositeVectorsError, slerp, unit
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.vector_params_helper import get_ef_search, get_ef_search_for_limit

_REFUSED = "20261223-055921-a-song-path-or-alchemy-mix-is-refused-when-its-songs-backbone-or-length-"
_EVEN = "20261223-055921-a-song-path-interpolates-between-the-two-songs-embeddings-and-evens-out-"
_FAST = "20261223-055921-a-path-or-alchemy-request-on-a-46-000-song-library-answers-in-under-a-se"
_LIBRARY = LibraryIdentity(library_uuid="00000000-0000-0000-0000-000000000002")


def _vector(seed: int = 1, dim: int = 1280) -> np.ndarray:
    return unit(np.random.default_rng(seed).standard_normal(dim))


@pytest.mark.spec(_REFUSED)
@pytest.mark.parametrize("weight", [1.0, 0.1, 10.0])
def test_one_recording_added_and_subtracted_cancels_despite_half_precision_storage(weight: float) -> None:
    v = _vector()
    stored = v.astype(np.float16).astype(np.float32)  # what the database keeps of the same recording
    assert not np.array_equal(v, stored)
    with pytest.raises(AlchemyCancelledError):
        alchemy_target([(v, weight)], [(stored, weight)])
    with pytest.raises(AlchemyCancelledError):
        alchemy_target([(v, weight), (_vector(2), 2.0)], [(stored, weight), (_vector(2).astype(np.float16), 2.0)])


@pytest.mark.spec(_REFUSED)
def test_similar_but_different_songs_do_not_cancel() -> None:
    v = _vector()
    other = unit(v + 0.02 * _vector(9))  # cosine about 0.9998, a different song
    assert float(v @ other) < 1.0 - 1e-5
    target = alchemy_target([(v, 1.0)], [(other, 1.0)])
    assert np.isclose(np.linalg.norm(target), 1.0)
    # weights scale the sum and its tolerance together
    alchemy_target([(v, 10.0)], [(other, 10.0)])
    alchemy_target([(v, 0.1)], [(other, 0.1)])


@pytest.mark.spec(_REFUSED)
def test_slerp_refuses_opposite_ends_and_a_path_between_them_is_a_song_path_error() -> None:
    a = _vector(3, 16)
    with pytest.raises(OppositeVectorsError):
        slerp(a, -a, 0.5)
    with pytest.raises(OppositeVectorsError):
        slerp(a, unit(-a.astype(np.float16).astype(np.float32)), 0.5)
    assert np.isclose(np.linalg.norm(slerp(a, unit(a + 0.3 * _vector(4, 16)), 0.5)), 1.0)
    start = PathSong(SongIdentity(_LIBRARY, "a.flac"), a, "x", None)
    end = PathSong(SongIdentity(_LIBRARY, "b.flac"), -a, "y", None)
    with pytest.raises(SongPathError, match="opposite"):
        build_song_path(start, end, 5, lambda q, _k: [[] for _ in q], artist_step=1)


def _songs(count: int = 60, dim: int = 8) -> list[PathSong]:
    rng = np.random.default_rng(11)
    vectors = rng.standard_normal((count, dim)).astype(np.float32)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    return [PathSong(SongIdentity(_LIBRARY, f"s{i}.flac"), vectors[i], f"a{i}", None) for i in range(count)]


@pytest.mark.spec(_EVEN)
def test_a_smoothing_round_that_does_not_even_the_steps_out_is_not_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    songs = _songs()
    matrix = np.stack([s.vector for s in songs])

    def search(queries, k):
        return [[songs[j] for j in np.argsort(-(matrix @ q))[:k]] for q in queries]

    start, end = songs[0], songs[1]
    plain = build_song_path(start, end, 9, search, artist_step=1, passes=0)
    calls = []

    def worsen(path, targets, pools, artist_step, target_weight) -> None:
        calls.append(1)
        free = [s for s in songs if s not in path]
        path[1] = max(free, key=lambda s: float(s.vector @ path[0].vector) * -1)  # a far-off song

    monkeypatch.setattr(ml_song_path_comp, "_even_out", worsen)
    smoothed = build_song_path(start, end, 9, search, artist_step=1, passes=3)
    assert [p.song for p in smoothed] == [p.song for p in plain]
    assert len(calls) == 1  # and it stopped after the first round that did not help
    assert step_distance_spread(smoothed) == step_distance_spread(plain)


@pytest.mark.spec(_FAST)
def test_ef_search_for_a_limit_is_at_least_the_default_and_the_limit_and_at_most_1000() -> None:
    assert get_ef_search_for_limit(40) == get_ef_search(0) == 100
    assert get_ef_search_for_limit(1) == 100
    assert get_ef_search_for_limit(300) == 300
    assert get_ef_search_for_limit(1000) == 1000
    assert get_ef_search_for_limit(5000) == 1000
