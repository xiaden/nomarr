"""Embeddings of different sizes share one table, each backbone with its own HNSW index."""

from __future__ import annotations

import pytest
from sqlalchemy import event, text

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


@pytest.mark.spec("20261221-061057-cold-only-deterministic-postgresql-vector-retrieval")
@pytest.mark.parametrize(
    ("backbone", "vectors"),
    [
        ("bb_wide", [[1.0, 0.0, 0.0, 0.0], [0.9, 0.1, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0]]),
        ("bb_narrow", [[1.0, 0.0], [0.8, 0.2], [0.0, 1.0]]),
    ],
)
def test_each_backbone_stores_its_own_size_and_searches_by_cosine(db, seed_data, backbone, vectors) -> None:
    """effnet (1280-dim) and musicnn (200-dim) embeddings are stored together."""
    repo = db._vector_repo
    song_ids = [repo._resolve_song_storage_id(song) for song in seed_data["song_identities"]]
    try:
        for song_id, vector in zip(song_ids, vectors, strict=True):
            repo.insert_embedding(song_id, backbone, "model", vector)
        assert repo.drain_hot_to_cold(backbone) == 3

        assert repo.has_cold_hnsw_index(backbone)
        nearest = repo.find_nearest(vectors[0], backbone, limit=3)
        assert [result["song_id"] for result in nearest] == song_ids
        assert nearest[0]["score"] == pytest.approx(1.0, abs=1e-3)
    finally:
        db._scoped.execute(text("DELETE FROM embeddings WHERE backbone_id = :b"), {"b": backbone})
        db._scoped.commit()


@pytest.mark.spec("20261221-061057-cold-only-deterministic-postgresql-vector-retrieval")
def test_a_drain_moves_its_rows_in_chunks_each_its_own_statement(db, seed_data) -> None:
    """One UPDATE over 25,809 hot effnet rows hits the 30 s statement timeout.

    Turning a row cold inserts it into the HNSW index (~4 ms per effnet row), so a
    backlog must move in chunks small enough for each statement to finish.
    """
    repo = db._vector_repo
    engine = db._scoped.get_bind()
    song_ids = [repo._resolve_song_storage_id(song) for song in seed_data["song_identities"]][:3]
    updated: list[int] = []

    def count_updates(_conn, cursor, statement, *_args) -> None:
        if statement.lstrip().upper().startswith("UPDATE EMBEDDINGS"):
            updated.append(cursor.rowcount)

    event.listen(engine, "after_cursor_execute", count_updates)
    try:
        for i, song_id in enumerate(song_ids):
            repo.insert_embedding(song_id, "bb_chunked", "model", [1.0, float(i)])
        assert repo.drain_hot_to_cold("bb_chunked", chunk=2) == 3
        assert updated == [2, 1]
        stats = repo.get_embedding_stats("bb_chunked")
        assert (stats["hot_count"], stats["cold_count"]) == (0, 3)
    finally:
        event.remove(engine, "after_cursor_execute", count_updates)
        db._scoped.execute(text("DELETE FROM embeddings WHERE backbone_id = 'bb_chunked'"))
        db._scoped.execute(text("DROP INDEX IF EXISTS ix_embeddings_cold_hnsw_bb_chunked"))
        db._scoped.commit()
