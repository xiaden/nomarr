"""Unit tests for SongStateRepository."""

from __future__ import annotations

import pytest
from sqlalchemy import insert

from nomarr.helpers.constants.file_states import (
    STATE_CALIBRATED,
    STATE_PROCESSED,
)
from nomarr.persistence.database.song_state_repo import SongStateRepository
from nomarr.persistence.models.library import Library
from nomarr.persistence.models.song import Song


def _create_library_and_song(session) -> tuple[int, int]:
    """Helper: insert a library and song, return (library_id, song_id)."""
    lib_r = session.execute(
        insert(Library).values(
            name="State Lib",
            path="/state/lib",
            library_type="music",
            auto_curate=0,
            created_at=1000,
            updated_at=1000,
        )
    )
    lib_id = lib_r.inserted_primary_key[0]
    song_r = session.execute(
        insert(Song).values(
            library_id=lib_id,
            path="/state/lib/test.mp3",
            normalized_path="/state/lib/test.mp3",
            file_size=1000,
            modified_time=1000,
            duration_seconds=180,
            needs_tagging=0,
            tagged=0,
            created_at=1000,
        )
    )
    song_id = song_r.inserted_primary_key[0]
    return lib_id, song_id


@pytest.mark.unit
@pytest.mark.integration
@pytest.mark.requires_database
class TestSongStateRepository:
    """Tests for SongStateRepository CRUD and query methods."""

    @pytest.mark.spec("20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes")
    @pytest.mark.proves("Analysed, calibrated, written, hydrated, scanned and errored change independently")
    def test_get_song_states_includes_assignments_on_other_axes(self, pg_session) -> None:
        """The single-song accessor should return all independent axes."""
        repo = SongStateRepository(pg_session)
        repo.bootstrap_states([])
        _, song_id = _create_library_and_song(pg_session)

        repo.assign_state(song_id, STATE_CALIBRATED)
        repo.assign_state(song_id, STATE_PROCESSED)

        assert repo.get_song_states(song_id) == {STATE_CALIBRATED, STATE_PROCESSED}
