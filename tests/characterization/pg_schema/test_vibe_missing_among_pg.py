"""Vibe vectors in PostgreSQL: counting which of a list of songs still lack a current vector."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from nomarr.components.library.library_song_mutation_comp import update_last_tagged_at
from nomarr.helpers.dataclasses.vector_dataclass import BackboneVectorWrite

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]

TAG = "vibe:testtag00001"


@pytest.mark.spec("20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c")
def test_only_listed_songs_that_still_lack_a_vector_are_counted(db, seed_data, pg_engine) -> None:
    """A song given its vector, an unknown path and an empty list are not counted."""
    songs = list(seed_data["song_identities"])
    with pg_engine.begin() as connection:
        connection.execute(text("UPDATE songs SET is_valid = 1"))
    for song in songs:
        update_last_tagged_at(db, song)
    listed = {item.song: item.path for item in db.ml.list_songs_missing_vector("vibe", TAG, 100)}
    paths = [listed[s] for s in songs]
    assert db.ml.count_songs_missing_vector_among("vibe", TAG, [*paths, "/nowhere.flac"]) == len(songs)
    assert db.ml.count_songs_missing_vector_among("vibe", TAG, []) == 0
    db.ml.replace_song_backbone_vector(
        songs[0], "vibe", BackboneVectorWrite(vector=(1.0,) + (0.0,) * 511, model_suite_hash=TAG, num_segments=1)
    )
    assert db.ml.count_songs_missing_vector_among("vibe", TAG, paths) == len(songs) - 1
