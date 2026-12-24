"""Unit tests for SongStateRepository."""

from __future__ import annotations

import pytest
from sqlalchemy import delete, insert, select

from nomarr.helpers.constants.file_states import (
    STATE_CALIBRATED,
    STATE_HYDRATED,
    STATE_NOT_HYDRATED,
    STATE_PROCESSED,
)
from nomarr.persistence.database.song_state_repo import SongStateRepository
from nomarr.persistence.models.library import Library
from nomarr.persistence.models.song import Song
from nomarr.persistence.models.song_state import SongState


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
    @pytest.mark.proves("preserving unrelated state assignments")
    def test_get_song_states_includes_assignments_on_other_axes(self, pg_session) -> None:
        """The single-song accessor should return all independent axes."""
        repo = SongStateRepository(pg_session)
        repo.bootstrap_states([])
        _, song_id = _create_library_and_song(pg_session)

        repo.assign_state(song_id, STATE_CALIBRATED)
        repo.assign_state(song_id, STATE_PROCESSED)

        assert repo.get_song_states(song_id) == {STATE_CALIBRATED, STATE_PROCESSED}

    @pytest.mark.spec("20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes")
    @pytest.mark.proves("persisted as per-song state assignments")
    def test_assign_state(self, pg_session) -> None:
        """assign_state should create a song-state assignment."""
        repo = SongStateRepository(pg_session)
        repo.bootstrap_states([])
        _, song_id = _create_library_and_song(pg_session)

        repo.assign_state(song_id, STATE_PROCESSED)
        assert repo.get_song_states(song_id) == {STATE_PROCESSED}

    @pytest.mark.spec("20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes")
    @pytest.mark.spec("20261221-061020-rescanning-a-library-never-resets-the-processing-state-of-songs-it-alrea")
    @pytest.mark.proves("existing songs keep their ML and calibration state")
    def test_ensure_song_state_does_not_override(self, pg_session) -> None:
        """ensure_song_state should leave an existing assignment untouched."""
        repo = SongStateRepository(pg_session)
        repo.bootstrap_states([])
        _, song_id = _create_library_and_song(pg_session)

        repo.assign_state(song_id, "hydrated")
        repo.ensure_song_state(song_id, STATE_PROCESSED)
        assert repo.get_song_states(song_id) == {"hydrated"}
        assert repo.get_song_states_for_songs([song_id])[song_id] == {"hydrated"}

    @pytest.mark.spec("20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes")
    @pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
    @pytest.mark.proves("transition the hydration state while preserving unrelated state axes")
    def test_transition_to_hydrated_seeds_unseeded_states(self, pg_session) -> None:
        """Hydration should not no-op when the state lookup is empty."""
        repo = SongStateRepository(pg_session)
        pg_session.execute(delete(SongState))
        pg_session.commit()
        _, song_id = _create_library_and_song(pg_session)

        repo.transition_to_hydrated([song_id])

        assert repo.get_song_states(song_id) == {STATE_HYDRATED}
        assert pg_session.execute(select(SongState)).scalars().all()
        assert repo.get_song_states_for_songs([song_id])[song_id] == {STATE_HYDRATED}
        assert STATE_NOT_HYDRATED not in repo.get_song_states(song_id)
