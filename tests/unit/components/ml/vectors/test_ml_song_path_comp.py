"""Song path walk: interpolated targets, evened steps, once-only songs, artist spreading."""

from __future__ import annotations

import numpy as np
import pytest

from nomarr.components.ml.vectors.ml_song_path_comp import (
    PathSong,
    SongPathError,
    build_song_path,
    step_distance_spread,
    step_similarities,
)
from nomarr.components.ml.vectors.ml_vector_math_comp import slerp, unit
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity

_LIBRARY = LibraryIdentity(library_uuid="00000000-0000-0000-0000-000000000001")


def _library(count: int = 3000, dim: int = 48, artists: int = 300, seed: int = 5) -> list[PathSong]:
    rng = np.random.default_rng(seed)
    centres = unit_rows(rng.standard_normal((40, dim)))
    vectors = unit_rows(centres[rng.integers(0, 40, count)] + rng.standard_normal((count, dim)) * 0.12)
    owners = rng.integers(0, artists, count)
    return [
        PathSong(
            song=SongIdentity(library=_LIBRARY, normalized_path=f"s{i}.flac"),
            vector=vectors[i],
            artist=f"artist {owners[i]}",
            copy_key=(f"title {i % (count - 30)}", f"artist {owners[i]}"),
        )
        for i in range(count)
    ]


def unit_rows(matrix: np.ndarray) -> np.ndarray:
    return (matrix / np.linalg.norm(matrix, axis=1, keepdims=True)).astype(np.float32)


def _searcher(songs: list[PathSong]):
    matrix = np.stack([s.vector for s in songs])

    def search_many(queries, k):
        scores = np.stack(queries) @ matrix.T
        return [[songs[j] for j in np.argsort(-row)[:k]] for row in scores]

    return search_many


def _far_pair(songs: list[PathSong]) -> tuple[PathSong, PathSong]:
    matrix = np.stack([s.vector for s in songs[:-30]])
    return songs[0], songs[int(np.argmin(matrix @ songs[0].vector))]


@pytest.mark.spec("20261223-055551-a-song-path-lists-each-recording-once-with-its-start-and-end-in-place-an")
def test_a_path_starts_and_ends_in_place_and_lists_each_song_and_copy_once() -> None:
    songs = _library()
    start, end = _far_pair(songs)
    path = build_song_path(start, end, 30, _searcher(songs), artist_step=5)
    assert len(path) == 30
    assert path[0] == start
    assert path[-1] == end
    assert len({p.song for p in path}) == 30
    assert len({p.copy_key for p in path}) == 30


@pytest.mark.spec("20261223-055551-a-song-path-lists-each-recording-once-with-its-start-and-end-in-place-an")
def test_a_path_leaves_out_a_library_copy_of_its_start() -> None:
    songs = _library()
    copy = songs[-30]  # same title and artist key as songs[-30 % ...]; make it a copy of the start
    start = PathSong(song=songs[0].song, vector=songs[0].vector, artist="x", copy_key=("same", "x"))
    twin = PathSong(song=songs[1].song, vector=songs[0].vector, artist="x", copy_key=("same", "x"))
    pool = [start, twin, *songs[2:]]
    _, end = _far_pair(pool)
    path = build_song_path(start, end, 12, _searcher(pool), artist_step=2)
    assert twin.song not in {p.song for p in path}
    assert copy is not None


@pytest.mark.spec("20261223-055551-a-song-path-lists-each-recording-once-with-its-start-and-end-in-place-an")
def test_a_larger_artist_step_spreads_artists_more() -> None:
    songs = _library(artists=15)  # about 200 songs per artist, so the artist rule has work to do
    start, end = _far_pair(songs)

    def most_repeats(step: int) -> int:
        path = build_song_path(start, end, 40, _searcher(songs), artist_step=step)
        counts: dict[str, int] = {}
        for p in path:
            counts[p.artist] = counts.get(p.artist, 0) + 1
        return max(counts.values())

    assert most_repeats(0) > most_repeats(40)


@pytest.mark.spec("20261223-055921-a-song-path-interpolates-between-the-two-songs-embeddings-and-evens-out-")
def test_smoothing_makes_the_steps_more_even_than_the_plain_interpolated_pick() -> None:
    songs = _library()
    pairs = [(songs[i], _far_pair(songs[i:] + songs[:i])[1]) for i in range(0, 60, 6)]
    search = _searcher(songs)
    plain = [step_distance_spread(build_song_path(a, b, 25, search, artist_step=4, passes=0)) for a, b in pairs]
    even = [step_distance_spread(build_song_path(a, b, 25, search, artist_step=4)) for a, b in pairs]
    assert np.mean(even) < np.mean(plain) * 0.8


@pytest.mark.spec("20261223-055921-a-song-path-interpolates-between-the-two-songs-embeddings-and-evens-out-")
def test_the_targets_lie_on_the_arc_between_the_two_songs() -> None:
    a, b = unit(np.array([1.0, 0.0, 0.0])), unit(np.array([0.0, 1.0, 0.0]))
    middle = slerp(a, b, 0.5)
    assert np.allclose(middle, unit(np.array([1.0, 1.0, 0.0])), atol=1e-6)
    assert np.isclose(np.linalg.norm(slerp(a, b, 0.3)), 1.0)
    assert np.allclose(slerp(a, a, 0.5), a)  # identical ends do not divide by zero
    songs = _library()
    start, end = _far_pair(songs)
    path = build_song_path(start, end, 9, _searcher(songs), artist_step=1)
    sims = step_similarities(path)
    assert sims[0] == 1.0
    assert all(-1.0 <= s <= 1.0 for s in sims)


@pytest.mark.spec("20261223-055921-a-song-path-or-alchemy-mix-is-refused-when-its-songs-backbone-or-length-")
def test_a_path_fails_when_the_library_has_too_few_distinct_songs() -> None:
    songs = _library(count=20, artists=5)
    start, end = songs[0], songs[10]
    with pytest.raises(SongPathError):
        build_song_path(start, end, 30, _searcher(songs[:20]), artist_step=1)


@pytest.mark.spec("20261223-055921-a-path-or-alchemy-request-on-a-46-000-song-library-answers-in-under-a-se")
def test_a_path_asks_the_index_about_only_every_other_step() -> None:
    songs = _library()
    start, end = _far_pair(songs)
    search = _searcher(songs)
    asked: list[int] = []

    def counting(queries, k):
        asked.append(len(queries))
        return search(queries, k)

    path = build_song_path(start, end, 50, counting, artist_step=5)
    assert len(path) == 50
    assert asked == [25]  # 48 steps between the ends: every second one and the last, no second round of searches
