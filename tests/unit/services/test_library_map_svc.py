"""The library map builds itself, places new songs without moving old ones, and rebuilds when enough changed."""

from __future__ import annotations

from dataclasses import replace
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from nomarr.components.ml.vectors.ml_library_map_comp import FittedLayout, fit_layout, place_vectors
from nomarr.helpers.build_retry_helper import AutoBuildRetry
from nomarr.helpers.constants.library_map import LIBRARY_MAP_REBUILD_FRACTION, MIN_SONGS_FOR_MAP
from nomarr.helpers.constants.retry_policy import (
    CACHE_BUILD_ATTEMPTS,
    CACHE_BUILD_RETRY_DELAYS_SECONDS,
    CACHE_STALE_CHECK_SECONDS,
)
from nomarr.helpers.dataclasses.library_map_dataclass import LayoutCounts, LayoutRecord, PendingVectors
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import ColdVectors, ColdVectorSignature
from nomarr.services.library_map_svc import LibraryMapService

LIB = LibraryIdentity(library_uuid="2621ebfb-71ff-4168-a812-5342ca310e8c")


def _songs(count: int, start: int = 0) -> tuple[SongIdentity, ...]:
    return tuple(SongIdentity(library=LIB, normalized_path=f"{i}.flac") for i in range(start, start + count))


def _vectors(count: int, dims: int = 8, seed: int = 0) -> np.ndarray:
    return np.random.default_rng(seed).normal(size=(count, dims)).astype(np.float32)


class _Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def _fitted() -> FittedLayout:
    return fit_layout("umap", _vectors(30))[0]


def _record(built: int = 100, placed: int = 0) -> LayoutRecord:
    fitted = _fitted()
    return LayoutRecord(
        backbone="effnet",
        algorithm="umap",
        params={},
        origin_x=fitted.origin[0],
        origin_y=fitted.origin[1],
        scale=fitted.scale,
        space_origin=fitted.space_origin,
        space_scale=fitted.space_scale,
        built_count=built,
        placed_count=placed,
        vector_count=built,
        vector_updated_ms=5,
        built_at_ms=1,
        revision=1,
    )


def _service(
    *, vectors: int = 100, layout: LayoutRecord | None = None, points: int = 100, waiting: int = 0
) -> tuple[LibraryMapService, MagicMock, MagicMock, _Clock]:
    db, bts, clock = MagicMock(), MagicMock(), _Clock()
    db.ml.cold_vector_signature.return_value = ColdVectorSignature(count=vectors, last_updated_ms=5)
    db.ml.library_map.get_layout.return_value = layout
    db.ml.library_map.counts.return_value = LayoutCounts(points=points, without_point=waiting)
    service = LibraryMapService(db, bts, lambda: "effnet", clock)
    return service, db, bts, clock


def _next_check(clock: _Clock) -> None:
    clock.now += CACHE_STALE_CHECK_SECONDS + 1


@pytest.mark.spec("20261223-055500-the-library-map-builds-itself-places-new-songs-by-projection-and-rebuild")
@pytest.mark.unit
@pytest.mark.proves(
    "a second trigger during a build starts nothing and a manual Build from the UI shares the same task."
)
def test_a_missing_map_starts_exactly_one_build_and_a_second_trigger_starts_none() -> None:
    service, _, bts, clock = _service(layout=None, points=0)

    service.ensure_fresh()
    _next_check(clock)
    service.ensure_fresh()  # the build is still running
    service.start_build()  # a manual Build shares the same slot

    assert bts.start_task.call_count == 1
    assert service.status()["build"]["running"] is True


@pytest.mark.spec("20261223-055500-the-library-map-builds-itself-places-new-songs-by-projection-and-rebuild")
@pytest.mark.unit
@pytest.mark.proves("With nothing to build from, nothing starts.")
def test_with_too_few_songs_to_build_from_nothing_starts() -> None:
    service, _, bts, _ = _service(vectors=MIN_SONGS_FOR_MAP - 1, layout=None, points=0)

    service.ensure_fresh()

    assert bts.start_task.call_count == 0


@pytest.mark.spec("20261223-055500-the-library-map-builds-itself-places-new-songs-by-projection-and-rebuild")
@pytest.mark.unit
@pytest.mark.proves("in the background, without a rebuild")
def test_songs_without_a_point_are_placed_while_few_have_changed() -> None:
    few = int(LIBRARY_MAP_REBUILD_FRACTION * 100) - 1
    service, _, bts, _ = _service(layout=_record(built=100), points=100, waiting=few)

    assert service.plan("effnet") == "place"
    service.ensure_fresh()

    assert bts.start_task.call_count == 1
    assert service.status()["build"]["kind"] == "place"


@pytest.mark.spec("20261223-055500-the-library-map-builds-itself-places-new-songs-by-projection-and-rebuild")
@pytest.mark.unit
@pytest.mark.proves("a full rebuild starts.")
def test_enough_added_songs_make_a_full_rebuild_not_a_placement() -> None:
    enough = int(LIBRARY_MAP_REBUILD_FRACTION * 100)
    service, _, _, _ = _service(layout=_record(built=100, placed=0), points=100, waiting=enough)

    assert service.plan("effnet") == "build"


@pytest.mark.spec("20261223-055500-the-library-map-builds-itself-places-new-songs-by-projection-and-rebuild")
@pytest.mark.unit
@pytest.mark.proves(
    "A stored layout drawn by an algorithm Nomarr does not have is rebuilt by itself, and answers until the new one is stored."
)
def test_a_layout_of_an_algorithm_nomarr_no_longer_has_is_rebuilt_by_itself() -> None:
    drawn_by_another = replace(_record(), algorithm="drawn-by-hand")
    service, _, bts, _ = _service(layout=drawn_by_another, points=100, waiting=0)

    assert service.plan("effnet") == "build"
    service.ensure_fresh()

    assert bts.start_task.call_count == 1
    assert service.status()["build"]["kind"] == "build"
    assert service.status()["ready"] is True  # the old map keeps answering meanwhile


@pytest.mark.spec("20261223-055500-the-library-map-layout-is-a-stored-cache-computed-from-one-backbone-s-co")
@pytest.mark.unit
@pytest.mark.proves("Asking how current the layout is does not read what placing needs, which is megabytes.")
def test_asking_how_current_the_map_is_does_not_read_the_megabytes_that_place_songs() -> None:
    service, db, _, _ = _service(layout=_record(), points=100, waiting=0)

    service.status()
    service.ensure_fresh()

    assert db.ml.library_map.get_basis.call_count == 0


@pytest.mark.spec("20261223-055500-the-library-map-builds-itself-places-new-songs-by-projection-and-rebuild")
@pytest.mark.unit
@pytest.mark.proves(
    "When the songs placed since the build plus the songs removed since it reach LIBRARY_MAP_REBUILD_FRACTION of the songs it was built from, a full rebuild starts."
)
def test_songs_placed_earlier_and_songs_removed_count_towards_the_rebuild() -> None:
    placed_earlier = _service(layout=_record(built=100, placed=6), points=106, waiting=4)[0]
    removed = _service(layout=_record(built=100, placed=0), points=90, waiting=0)[0]
    barely_changed = _service(layout=_record(built=100, placed=0), points=95, waiting=0)[0]

    assert placed_earlier.plan("effnet") == "build"  # 6 placed + 4 waiting
    assert removed.plan("effnet") == "build"  # 10 removed
    assert barely_changed.plan("effnet") is None  # 5 removed


@pytest.mark.spec("20261222-024156-the-mood-mix-and-sound-neighbour-indexes-build-themselves-once-in-the-ba")
@pytest.mark.unit
@pytest.mark.proves(
    "The signature is read before the build starts, so data written during a build leaves the result out of date."
)
def test_a_build_stores_the_vector_signature_read_before_it_started_and_places_every_song() -> None:
    service, db, bts, _ = _service(layout=None, points=0)
    songs, vectors = _songs(30), _vectors(30)
    db.ml.list_cold_vectors.return_value = ColdVectors(
        songs=songs, vectors=vectors, signature=ColdVectorSignature(count=30, last_updated_ms=77)
    )

    service.start_build()
    bts.start_task.call_args.args[0].fn()

    record, basis, stored_songs, places = db.ml.library_map.replace_layout.call_args.args
    assert (record.built_count, record.vector_count, record.vector_updated_ms) == (30, 30, 77)
    assert stored_songs == songs
    assert basis  # what placing later songs needs
    assert (places.plane.shape, places.space.shape) == ((30, 2), (30, 3))
    assert service.status()["build"]["running"] is False


@pytest.mark.spec("20261223-055500-the-library-map-builds-itself-places-new-songs-by-projection-and-rebuild")
@pytest.mark.unit
@pytest.mark.proves("without a rebuild, and a point is never moved by placement.")
def test_placement_adds_only_the_new_songs_and_never_rebuilds() -> None:
    layout = _record()
    service, db, bts, _ = _service(layout=layout, points=100, waiting=3)
    new = PendingVectors(songs=_songs(3, start=500), vectors=_vectors(3, seed=9))
    db.ml.library_map.pending_vectors.side_effect = [new, PendingVectors(songs=(), vectors=np.zeros((0, 0)))]
    db.ml.library_map.add_points.return_value = 3
    fitted = _fitted()
    db.ml.library_map.get_basis.return_value = fitted.basis

    service.start_placement()
    bts.start_task.call_args.args[0].fn()

    assert db.ml.library_map.replace_layout.call_count == 0
    backbone, songs, places = db.ml.library_map.add_points.call_args.args
    assert (backbone, songs) == ("effnet", new.songs)
    expected = place_vectors(fitted, new.vectors)
    np.testing.assert_allclose(places.plane, expected.plane, atol=1e-6)
    np.testing.assert_allclose(places.space, expected.space, atol=1e-6)


@pytest.mark.spec("20261223-055500-the-library-map-builds-itself-places-new-songs-by-projection-and-rebuild")
@pytest.mark.unit
@pytest.mark.proves("A failed build retries by the same bounded policy as the other caches")
def test_a_failing_build_is_retried_a_bounded_number_of_times(caplog: pytest.LogCaptureFixture) -> None:
    service, db, bts, clock = _service(layout=None, points=0)
    service._retry = AutoBuildRetry(clock)
    db.ml.list_cold_vectors.side_effect = RuntimeError("boom")

    def run_started_build() -> None:
        bts.start_task.call_args.args[0].fn()

    service.ensure_fresh()
    run_started_build()
    assert service.status()["build"]["error"] == "boom"

    service.ensure_fresh()  # inside the wait after a failure: nothing new starts
    assert bts.start_task.call_count == 1

    for attempt in range(1, CACHE_BUILD_ATTEMPTS):
        clock.now += CACHE_BUILD_RETRY_DELAYS_SECONDS[min(attempt, len(CACHE_BUILD_RETRY_DELAYS_SECONDS)) - 1]
        service.ensure_fresh()
        assert bts.start_task.call_count == attempt + 1
        run_started_build()

    clock.now += 10**6
    service.ensure_fresh()
    assert bts.start_task.call_count == CACHE_BUILD_ATTEMPTS
    assert service.status()["build"]["gave_up"] is True
    assert "giving up" in caplog.text

    assert service.start_build()  # pressing Build starts the count again
    assert service._retry.failures == 0


@pytest.mark.spec("20261223-055500-the-library-map-builds-itself-places-new-songs-by-projection-and-rebuild")
@pytest.mark.unit
@pytest.mark.proves("stops after the unit of work in hand when asked.")
def test_a_build_asked_to_stop_stores_nothing() -> None:
    service, db, bts, _ = _service(layout=None, points=0)
    db.ml.list_cold_vectors.return_value = ColdVectors(
        songs=_songs(30), vectors=_vectors(30), signature=ColdVectorSignature(count=30, last_updated_ms=1)
    )

    service.start_build()
    service.stop()
    with patch("nomarr.services.library_map_svc.return_freed_memory"):
        bts.start_task.call_args.args[0].fn()

    assert db.ml.library_map.replace_layout.call_count == 0
    assert service.status()["build"]["running"] is False


@pytest.mark.spec("20261224-111124-a-settled-map-is-rebuilt-at-most-once-an-interval")
@pytest.mark.proves(
    "Once a map holds enough songs to be settled, a full rebuild starts at most once per interval, and new songs are placed on the current layout meanwhile (constants in nomarr/helpers/constants)."
)
@pytest.mark.unit
def test_a_settled_map_rebuilds_at_most_once_an_interval_and_places_songs_meanwhile() -> None:
    from nomarr.helpers.constants.library_map import LIBRARY_MAP_REBUILD_MIN_INTERVAL_S, LIBRARY_MAP_SETTLED_SONGS
    from nomarr.helpers.time_helper import now_ms

    built = LIBRARY_MAP_SETTLED_SONGS
    grown = built // 2  # far past the rebuild share
    now = now_ms().value
    fresh = replace(_record(built=built), built_at_ms=now)
    old = replace(_record(built=built), built_at_ms=now - LIBRARY_MAP_REBUILD_MIN_INTERVAL_S * 1000 - 1)
    small = replace(_record(built=built - 1), built_at_ms=now)

    assert _service(layout=fresh, points=built, waiting=grown)[0].plan("effnet") == "place"
    assert _service(layout=old, points=built, waiting=grown)[0].plan("effnet") == "build"
    assert _service(layout=small, points=built - 1, waiting=grown)[0].plan("effnet") == "build"
