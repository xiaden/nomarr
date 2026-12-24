"""Vibe vectors in PostgreSQL: counting the songs that lack a current vector, per library."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from nomarr.helpers.constants.file_states import STATE_PROCESSED
from nomarr.helpers.dataclasses.vector_dataclass import BackboneVectorWrite

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]

TAG = "vibe:testtag00001"


@pytest.mark.spec("20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c")
@pytest.mark.proves("Home shows its progress for each library")
def test_songs_without_a_vector_are_counted_per_library_with_unreadable_ones_apart(db, seed_data) -> None:
    """Unreadable paths are counted apart, an unknown path not at all, and a song given its vector no more."""
    songs = list(seed_data["song_identities"])
    db.app.set_song_state(songs, STATE_PROCESSED)
    listed = {item.song: item.path for item in db.ml.list_songs_missing_vector("vibe", TAG, 100)}
    paths = [listed[s] for s in songs]
    libraries = {str(song.library.library_uuid) for song in songs}

    def counts(unreadable: list[str]) -> tuple[int, int]:
        found = db.ml.count_songs_missing_vector("vibe", TAG, unreadable)
        assert {library.library_uuid for library in found} == libraries
        return sum(library.missing for library in found), sum(library.unreadable for library in found)

    assert counts([]) == (len(songs), 0)
    assert counts([paths[0], "/nowhere.flac"]) == (len(songs) - 1, 1)
    db.ml.replace_song_backbone_vector(
        songs[0], "vibe", BackboneVectorWrite(vector=(1.0,) + (0.0,) * 511, model_suite_hash=TAG, num_segments=1)
    )
    assert counts(paths) == (0, len(songs) - 1)


@pytest.mark.spec("20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c")
@pytest.mark.proves(
    "Songs that are valid and have no vibe vector made by the installed model version are embedded by a background task."
)
def test_an_analysed_song_whose_tagged_time_a_rescan_cleared_still_gets_a_vector(db, seed_data, pg_engine) -> None:
    """The song's state says that it is analysed; a rescan empties last_tagged_at and keeps the state."""
    analysed, *others = list(seed_data["song_identities"])
    assert others
    db.app.set_song_state([analysed], STATE_PROCESSED)
    with pg_engine.begin() as connection:
        connection.execute(text("UPDATE songs SET last_tagged_at = NULL"))
    assert [item.song for item in db.ml.list_songs_missing_vector("vibe", TAG, 100)] == [analysed]
