"""Embeddings of different sizes share one table, each backbone with its own HNSW index."""

from __future__ import annotations

import pytest
from sqlalchemy import text

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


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
