"""Talk songs are found in one statement from the stored vectors, and the searches leave them out inside the query."""

from __future__ import annotations

import numpy as np
import pytest
from sqlalchemy import text

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]

_BACKBONE = "bb_talk"
_TALK = [[1.0, 0.0], [0.9, 0.1]]
_MUSIC = [[0.0, 1.0], [0.1, 0.9]]


def _embed(db, songs, vectors, model_ids) -> None:
    repo = db._vector_repo
    for song, vector, model in zip(songs, vectors, model_ids, strict=True):
        repo.insert_embedding(repo._resolve_song_storage_id(song), _BACKBONE, model, vector)
    repo.drain_hot_to_cold(_BACKBONE)


def _cleanup(db) -> None:
    db._scoped.execute(text("DELETE FROM embeddings WHERE backbone_id = :b"), {"b": _BACKBONE})
    db._scoped.execute(text(f"DROP INDEX IF EXISTS ix_embeddings_cold_hnsw_{_BACKBONE}"))
    db._scoped.commit()


@pytest.mark.spec("20261225-100103-a-track-counts-as-talk-when-its-sound-is-closer-to-descriptions-of-talk-")
@pytest.mark.proves("A track is talk when its best talk score is more than 0.03 above its best music score.")
def test_a_track_is_talk_when_its_best_talk_score_beats_its_best_music_score_by_the_margin(db, seed_data) -> None:
    """Spec: only the closest description of each kind counts, and the difference must exceed the margin."""
    spoken, sung, between = seed_data["song_identities"]
    try:
        _embed(db, [spoken, sung, between], [[1.0, 0.1], [0.1, 1.0], [0.7, 0.7]], ["m", "m", "m"])
        assert db.ml.talk_songs(_BACKBONE, "m", _TALK, _MUSIC, 0.03) == frozenset({spoken})
        # The difference of the second song is the first's, reversed: a margin above it keeps both out.
        assert db.ml.talk_songs(_BACKBONE, "m", _TALK, _MUSIC, 1.5) == frozenset()
        assert db.ml.talk_songs(_BACKBONE, "m", [], _MUSIC, 0.03) == frozenset()
    finally:
        _cleanup(db)


@pytest.mark.spec("20261225-100103-a-track-counts-as-talk-when-its-sound-is-closer-to-descriptions-of-talk-")
@pytest.mark.proves("A track without a vector made by the installed model is never talk.")
def test_a_vector_made_by_another_model_version_never_counts_as_talk(db, seed_data) -> None:
    """Spec: a vector from an older model is no evidence; a song with none at all is not in the set."""
    spoken, old, none = seed_data["song_identities"]
    try:
        _embed(db, [spoken, old], [[1.0, 0.1], [1.0, 0.1]], ["m", "older"])
        assert db.ml.talk_songs(_BACKBONE, "m", _TALK, _MUSIC, 0.03) == frozenset({spoken})
        assert none not in db.ml.talk_songs(_BACKBONE, "older", _TALK, _MUSIC, 0.03)
    finally:
        _cleanup(db)


@pytest.mark.spec("20261225-100103-a-track-counts-as-talk-when-its-sound-is-closer-to-descriptions-of-talk-")
@pytest.mark.proves("Talk is left out inside the vector search, because filtering afterwards would return short lists.")
def test_left_out_songs_are_dropped_before_the_limit_so_the_list_keeps_its_length(db, seed_data) -> None:
    """Spec: the nearest song is left out and the limit still returns as many songs as asked for."""
    first, second, third = seed_data["song_identities"]
    try:
        _embed(db, [first, second, third], [[1.0, 0.0], [0.9, 0.1], [0.0, 1.0]], ["m", "m", "m"])
        query = [1.0, 0.0]
        found = db.ml.search_similar_vectors(_BACKBONE, query, limit=2, leave_out=frozenset({first}))
        assert [m.song for m in found] == [second, third]
        assert [m.song for m in db.ml.search_similar_vectors(_BACKBONE, query, limit=2)] == [first, second]

        batch = db.ml.search_neighbours_batch(_BACKBONE, np.array([query]), limit=2, leave_out=[first])
        assert [batch.songs[i] for i in batch.hits[0]] == [second, third]
    finally:
        _cleanup(db)
