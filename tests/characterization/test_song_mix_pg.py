"""Song path and song alchemy on real PostgreSQL + pgvector: the vector index, the tags and the descriptors."""

from __future__ import annotations

import os
import statistics
import time
from collections import Counter

import numpy as np
import pytest
from sqlalchemy import create_engine

from nomarr.components.ml.vectors.ml_song_alchemy_comp import AlchemyCancelledError
from nomarr.helpers.constants.song_mix import SONG_MIX_MAX_LENGTH
from nomarr.helpers.song_locator_codec import decode_song_locator
from nomarr.workflows.song_mix import SongMixSeedError, find_song_alchemy, find_song_path

from .song_mix_seed import SeededLibrary, remove_library, seed_library

pytestmark = [pytest.mark.integration, pytest.mark.requires_database]

_COPIES = 20


@pytest.fixture(scope="module")
def small(run_alembic_migrations, db):
    engine = create_engine(run_alembic_migrations)
    seeded = seed_library(engine, "mixsmall", 1500, 32, artists=150, clusters=30, copies=_COPIES)
    yield seeded
    remove_library(engine, seeded)
    engine.dispose()


def _index_of(seeded: SeededLibrary, nomarr_file_key: str) -> int:
    payload = decode_song_locator(nomarr_file_key)
    return int(payload.path.removeprefix("s").removesuffix(".flac"))


def _far_pair(seeded: SeededLibrary) -> tuple[int, int]:
    similarity = seeded.vectors[: 1500 - _COPIES] @ seeded.vectors[0]
    return 0, int(np.argmin(similarity))


@pytest.mark.spec("20261224-131634-song-path-and-song-alchemy-build-playlists-by-moving-through-the-sound-s")
@pytest.mark.proves("walks smoothly from a start song to an end song")
def test_a_path_runs_from_start_to_end_listing_each_recording_once(small, db) -> None:
    start, end = _far_pair(small)
    songs = find_song_path(small.songs[start], small.songs[end], 25, "mixsmall", db)
    indexes = [_index_of(small, s["nomarr_file_key"] or "") for s in songs]
    assert len(songs) == 25
    assert indexes[0] == start
    assert indexes[-1] == end
    assert len(set(indexes)) == 25
    keys = [(s["title"], s["artist"]) for s in songs]
    assert len(set(keys)) == 25  # no library copy of a song twice
    assert songs[0]["score"] == 1.0
    assert all(-1.0 <= s["score"] <= 1.0 for s in songs)


@pytest.mark.spec("20261221-073412-artist-re-ranking-pushes-each-artist-s-next-song-back-by-a-step-in-rank")
@pytest.mark.proves("An artist's next song is pushed back by a step in rank instead of being capped")
def test_a_path_spreads_each_artist(small, db) -> None:
    start, end = _far_pair(small)
    songs = find_song_path(small.songs[start], small.songs[end], 50, "mixsmall", db)
    assert max(Counter(s["artist"] for s in songs).values()) <= 3


@pytest.mark.spec("20261224-131634-song-path-and-song-alchemy-build-playlists-by-moving-through-the-sound-s")
@pytest.mark.proves(
    "A request they cannot honour is refused with the reason, and never answered with a shorter or different list."
)
def test_a_path_is_refused_for_the_same_song_a_bad_length_and_a_missing_vector(small, db) -> None:
    a, b = small.songs[0], small.songs[1]
    with pytest.raises(ValueError, match="same song"):
        find_song_path(a, a, 10, "mixsmall", db)
    with pytest.raises(ValueError, match="copies of the same song"):
        find_song_path(a, small.songs[1500 - _COPIES], 10, "mixsmall", db)
    for length in (2, SONG_MIX_MAX_LENGTH + 1):
        with pytest.raises(ValueError, match="song path has"):
            find_song_path(a, b, length, "mixsmall", db)
    with pytest.raises(SongMixSeedError):
        find_song_path(a, b, 10, "no_such_backbone", db)


@pytest.mark.spec("20261222-034755-a-generated-playlist-or-mix-lists-each-song-once-and-leaves-out-its-seed")
@pytest.mark.proves("The seed and its copies are left out of the result.")
def test_alchemy_leaves_out_its_inputs_and_copies_and_lists_each_recording_once(small, db) -> None:
    added = [(small.songs[0], 1.0), (small.songs[1], 1.0)]
    songs = find_song_alchemy(added, [], 40, "mixsmall", db)
    indexes = {_index_of(small, s["nomarr_file_key"] or "") for s in songs}
    copies_of_inputs = {1500 - _COPIES + 0, 1500 - _COPIES + 1}  # library copies of songs 0 and 1
    assert len(songs) == 40
    assert not indexes & {0, 1}
    assert not indexes & copies_of_inputs
    assert len({(s["title"], s["artist"]) for s in songs}) == 40


@pytest.mark.spec("20261223-055551-song-alchemy-steers-a-target-vector-toward-added-songs-and-away-from-sub")
@pytest.mark.proves(
    "The target is the unit-normalised sum of the added songs' unit vectors times their weights minus the subtracted songs' unit vectors times their weights."
)
def test_alchemy_moves_toward_added_songs_and_away_from_subtracted_ones(small, db) -> None:
    a, b = 0, int(np.argmin(small.vectors[: 1500 - _COPIES] @ small.vectors[0]))
    c = int(np.argsort(small.vectors[: 1500 - _COPIES] @ small.vectors[0])[len(small.vectors) // 2])

    def mean_sim(songs, anchor: int) -> float:
        rows = [small.vectors[_index_of(small, s["nomarr_file_key"] or "")] for s in songs]
        return float(np.mean([r @ small.vectors[anchor] for r in rows]))

    plain = find_song_alchemy([(small.songs[a], 1.0)], [], 40, "mixsmall", db)
    away = find_song_alchemy([(small.songs[a], 1.0)], [(small.songs[b], 1.0)], 40, "mixsmall", db)
    assert mean_sim(away, b) < mean_sim(plain, b)
    light = find_song_alchemy([(small.songs[a], 1.0), (small.songs[c], 1.0)], [], 40, "mixsmall", db)
    heavy = find_song_alchemy([(small.songs[a], 1.0), (small.songs[c], 8.0)], [], 40, "mixsmall", db)
    assert mean_sim(heavy, c) > mean_sim(light, c)


@pytest.mark.spec("20261224-131634-song-path-and-song-alchemy-build-playlists-by-moving-through-the-sound-s")
@pytest.mark.proves(
    "A request they cannot honour is refused with the reason, and never answered with a shorter or different list."
)
def test_alchemy_is_refused_without_an_added_song_with_bad_input_or_when_inputs_cancel(small, db) -> None:
    a = small.songs[0]
    with pytest.raises(ValueError, match="at least one"):
        find_song_alchemy([], [(a, 1.0)], 10, "mixsmall", db)
    with pytest.raises(ValueError, match="weight"):
        find_song_alchemy([(a, 0.0)], [], 10, "mixsmall", db)
    with pytest.raises(ValueError, match="weight"):
        find_song_alchemy([(a, 11.0)], [], 10, "mixsmall", db)
    with pytest.raises(ValueError, match="At most"):
        find_song_alchemy([(small.songs[i], 1.0) for i in range(21)], [], 10, "mixsmall", db)
    with pytest.raises(ValueError, match="1 to"):
        find_song_alchemy([(a, 1.0)], [], 0, "mixsmall", db)
    with pytest.raises(AlchemyCancelledError):
        find_song_alchemy([(a, 1.0)], [(a, 1.0)], 10, "mixsmall", db)


@pytest.fixture(scope="module")
def scale(run_alembic_migrations, db):
    engine = create_engine(run_alembic_migrations)
    seeded = seed_library(engine, "mixscale", 46_000, 1280, artists=4_100, clusters=400, copies=100)
    yield seeded
    remove_library(engine, seeded)
    engine.dispose()


@pytest.mark.spec("20261224-131634-song-path-and-song-alchemy-build-playlists-by-moving-through-the-sound-s")
@pytest.mark.proves("Both answer on a library of tens of thousands of songs in well under a second.")
def test_a_path_and_an_alchemy_mix_on_46000_songs_answer_in_under_a_second(scale, db, capsys) -> None:
    rng = np.random.default_rng(3)
    paths: list[float] = []
    mixes: list[float] = []
    for _ in range(10):
        start, end = (int(i) for i in rng.integers(0, 45_900, 2))
        began = time.perf_counter()
        songs = find_song_path(scale.songs[start], scale.songs[end], 50, "mixscale", db)
        paths.append(time.perf_counter() - began)
        assert len(songs) == 50
        picks = [int(i) for i in rng.integers(0, 45_900, 4)]
        began = time.perf_counter()
        mix = find_song_alchemy(
            [(scale.songs[picks[0]], 1.0), (scale.songs[picks[1]], 2.0)],
            [(scale.songs[picks[2]], 1.0), (scale.songs[picks[3]], 1.0)],
            100,
            "mixscale",
            db,
        )
        mixes.append(time.perf_counter() - began)
        assert len(mix) == 100
    with capsys.disabled():
        print(
            f"\nSONG_MIX_TIMING path50 median={statistics.median(paths):.3f}s max={max(paths):.3f}s | "
            f"alchemy100 median={statistics.median(mixes):.3f}s max={max(mixes):.3f}s"
        )
    load = os.getloadavg()[0]
    if load > (os.cpu_count() or 1):
        pytest.skip(
            f"machine overloaded (1-minute load {load:.0f} above {os.cpu_count()} CPUs): wall time says nothing "
            "about the code; the statement count and index-use checks in test_song_mix_requests_pg.py still run"
        )
    assert statistics.median(paths) < 1.0
    assert statistics.median(mixes) < 1.0
