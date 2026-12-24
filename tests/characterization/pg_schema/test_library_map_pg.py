"""The library map's tables on real PostgreSQL: one layout per backbone, points that follow their songs."""

from __future__ import annotations

from unittest.mock import MagicMock

import numpy as np
import pytest
from sqlalchemy import text

from nomarr.helpers.dataclasses.library_map_dataclass import LayoutRecord
from nomarr.services.library_map_svc import LibraryMapService

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]

BACKBONE = "bb_map"


@pytest.fixture
def embedded(db, seed_data):
    """The three seed songs with a cold vector each for ``BACKBONE``; cleaned up afterwards."""
    repo = db._vector_repo
    songs = seed_data["song_identities"]
    vectors = [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.5]]
    try:
        for song, vector in zip(songs, vectors, strict=True):
            repo.insert_embedding(repo._resolve_song_storage_id(song), BACKBONE, "model", vector)
        repo.drain_hot_to_cold(BACKBONE)
        yield songs
    finally:
        db._scoped.execute(text("DELETE FROM library_map_layouts WHERE backbone_id = :b"), {"b": BACKBONE})
        db._scoped.execute(text("DELETE FROM embeddings WHERE backbone_id = :b"), {"b": BACKBONE})
        db._scoped.commit()


def _build(db) -> LibraryMapService:
    bts = MagicMock()
    service = LibraryMapService(db, bts, lambda: BACKBONE)
    assert service.start_build()
    bts.start_task.call_args.args[0].fn()
    return service


@pytest.mark.spec("20261223-055500-the-library-map-layout-is-a-stored-cache-computed-from-one-backbone-s-co")
@pytest.mark.proves("one row per song (x and y on the flat map, and three coordinates in space)")
def test_a_build_stores_one_layout_and_a_point_for_every_song_in_the_cold_vectors_order(db, embedded) -> None:
    service = _build(db)

    status = service.status()
    points = db.ml.library_map.list_points(BACKBONE)
    cold = db.ml.list_cold_vectors(BACKBONE)

    assert status["ready"] is True
    assert (status["songs"], status["built_count"], status["waiting"]) == (3, 3, 0)
    assert points.songs == cold.songs  # the order the two reads share
    for coordinates, dimensions in ((points.places.plane, 2), (points.places.space, 3)):
        assert coordinates.shape == (3, dimensions)
        assert 0.0 <= coordinates.min() <= coordinates.max() <= 1.0
    assert service.plan(BACKBONE) is None


@pytest.mark.spec("20261223-055500-the-library-map-layout-is-a-stored-cache-computed-from-one-backbone-s-co")
@pytest.mark.proves("A song whose row is deleted takes its point with it.")
def test_a_point_goes_with_its_song(db, embedded) -> None:
    _build(db)

    db._scoped.execute(
        text("DELETE FROM songs WHERE id = :id"), {"id": db._vector_repo._resolve_song_storage_id(embedded[0])}
    )
    db._scoped.commit()

    points = db.ml.library_map.list_points(BACKBONE)
    assert embedded[0] not in points.songs
    assert len(points.songs) == 2


@pytest.mark.spec("20261224-111040-a-new-map-layout-replaces-the-old-one-in-one-step")
@pytest.mark.proves("A rebuild replaces the stored layout and all its points in one step.")
def test_a_rebuild_replaces_the_whole_layout_in_one_step(db, embedded) -> None:
    service = _build(db)
    first = db.ml.library_map.get_layout(BACKBONE)
    assert first is not None

    bts = MagicMock()
    rebuilder = LibraryMapService(db, bts, lambda: BACKBONE)
    assert rebuilder.start_build()
    bts.start_task.call_args.args[0].fn()

    second = db.ml.library_map.get_layout(BACKBONE)
    assert second is not None
    assert (second.revision, second.placed_count) == (first.revision + 1, 0)
    assert db.ml.library_map.counts(BACKBONE).points == 3
    assert service.status()["ready"] is True


@pytest.mark.spec("20261223-055500-the-library-map-builds-itself-places-new-songs-by-projection-and-rebuild")
@pytest.mark.proves("a point is never moved by placement.")
def test_a_song_that_gains_a_vector_is_placed_without_moving_any_other_point(db, embedded) -> None:
    _build(db)
    before = db.ml.library_map.list_points(BACKBONE)
    layout = db.ml.library_map.get_layout(BACKBONE)
    assert layout is not None
    # Remove one point as if the song had gained its vector only now.
    db._scoped.execute(
        text("DELETE FROM library_map_points WHERE backbone_id = :b AND song_id = :id"),
        {"b": BACKBONE, "id": db._vector_repo._resolve_song_storage_id(embedded[2])},
    )
    db._scoped.commit()
    assert db.ml.library_map.counts(BACKBONE).without_point == 1

    bts = MagicMock()
    placer = LibraryMapService(db, bts, lambda: BACKBONE)
    assert placer.start_placement()
    bts.start_task.call_args.args[0].fn()

    after = db.ml.library_map.list_points(BACKBONE)
    after_layout = db.ml.library_map.get_layout(BACKBONE)
    assert after_layout is not None
    assert after.songs == before.songs
    np.testing.assert_allclose(after.places.plane, before.places.plane, atol=1e-5)
    np.testing.assert_allclose(after.places.space, before.places.space, atol=1e-5)
    assert (after_layout.placed_count, after_layout.revision) == (1, layout.revision + 1)
    assert db.ml.library_map.counts(BACKBONE).without_point == 0


@pytest.mark.spec("20261223-055500-the-library-map-layout-is-a-stored-cache-computed-from-one-backbone-s-co")
@pytest.mark.proves("one row per backbone (algorithm name, parameters, what the algorithm needs to place new songs")
def test_a_stored_layout_reads_back_exactly(db, embedded) -> None:
    _build(db)
    stored = db.ml.library_map.get_layout(BACKBONE)

    assert isinstance(stored, LayoutRecord)
    assert (stored.algorithm, stored.backbone) == ("umap", BACKBONE)
    assert stored.scale > 0
    assert db.ml.library_map.get_basis(BACKBONE)
    assert db.ml.library_map.get_basis("another") is None
