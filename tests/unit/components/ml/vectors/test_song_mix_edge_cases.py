"""Song path and alchemy edge cases: storage-precision cancellation, opposite ends, smoothing that gets worse, ef_search."""

from __future__ import annotations

import numpy as np
import pytest

from nomarr.components.ml.vectors.ml_song_alchemy_comp import AlchemyCancelledError, alchemy_target
from nomarr.components.ml.vectors.ml_song_path_comp import (
    PathSong,
    SongPathError,
    build_song_path,
)
from nomarr.components.ml.vectors.ml_vector_math_comp import OppositeVectorsError, slerp, unit
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity

_LIBRARY = LibraryIdentity(library_uuid="00000000-0000-0000-0000-000000000002")


def _vector(seed: int = 1, dim: int = 1280) -> np.ndarray:
    return unit(np.random.default_rng(seed).standard_normal(dim))


@pytest.mark.spec("20261223-055551-song-alchemy-steers-a-target-vector-toward-added-songs-and-away-from-sub")
@pytest.mark.proves("Songs that cancel each other out are refused")
@pytest.mark.parametrize("weight", [1.0, 0.1, 10.0])
def test_one_recording_added_and_subtracted_cancels_despite_half_precision_storage(weight: float) -> None:
    v = _vector()
    stored = v.astype(np.float16).astype(np.float32)  # what the database keeps of the same recording
    assert not np.array_equal(v, stored)
    with pytest.raises(AlchemyCancelledError):
        alchemy_target([(v, weight)], [(stored, weight)])
    with pytest.raises(AlchemyCancelledError):
        alchemy_target([(v, weight), (_vector(2), 2.0)], [(stored, weight), (_vector(2).astype(np.float16), 2.0)])


@pytest.mark.spec("20261223-055551-song-alchemy-steers-a-target-vector-toward-added-songs-and-away-from-sub")
@pytest.mark.proves("not two songs that merely sound alike")
def test_similar_but_different_songs_do_not_cancel() -> None:
    v = _vector()
    other = unit(v + 0.02 * _vector(9))  # cosine about 0.9998, a different song
    assert float(v @ other) < 1.0 - 1e-5
    target = alchemy_target([(v, 1.0)], [(other, 1.0)])
    assert np.isclose(np.linalg.norm(target), 1.0)
    # weights scale the sum and its tolerance together
    alchemy_target([(v, 10.0)], [(other, 10.0)])
    alchemy_target([(v, 0.1)], [(other, 0.1)])


@pytest.mark.spec("20261224-131634-song-path-and-song-alchemy-build-playlists-by-moving-through-the-sound-s")
@pytest.mark.proves(
    "A request they cannot honour is refused with the reason, and never answered with a shorter or different list."
)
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
