"""Unit tests for SongStateRepository."""

from __future__ import annotations

import pytest
from sqlalchemy import delete, insert, select

from nomarr.helpers.constants.file_states import (
    ALL_STATE_VERTICES,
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
            is_valid=1,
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
    def test_get_song_states_includes_assignments_on_other_axes(self, pg_session) -> None:
        """The single-song accessor should return all independent axes."""
        repo = SongStateRepository(pg_session)
        repo.bootstrap_states([])
        _, song_id = _create_library_and_song(pg_session)

        repo.assign_state(song_id, STATE_CALIBRATED)
        repo.assign_state(song_id, STATE_PROCESSED)

        assert repo.get_song_states(song_id) == {STATE_CALIBRATED, STATE_PROCESSED}

    @pytest.mark.spec("20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes")
    def test_assign_state(self, pg_session) -> None:
        """assign_state should create a song-state assignment."""
        repo = SongStateRepository(pg_session)
        repo.bootstrap_states([])
        _, song_id = _create_library_and_song(pg_session)

        repo.assign_state(song_id, STATE_PROCESSED)
        assert repo.get_song_states(song_id) == {STATE_PROCESSED}

    @pytest.mark.spec("20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes")
    def test_assign_state_unknown_raises(self, pg_session) -> None:
        """assign_state should raise ValueError for unknown state name."""
        repo = SongStateRepository(pg_session)
        repo.bootstrap_states([])
        _, song_id = _create_library_and_song(pg_session)

        with pytest.raises(ValueError, match="Unknown song state"):
            repo.assign_state(song_id, "nonexistent_state")

    @pytest.mark.spec("20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes")
    def test_ensure_song_state_fresh_song(self, pg_session) -> None:
        """ensure_song_state should assign state to a song with no state yet."""
        repo = SongStateRepository(pg_session)
        repo.bootstrap_states([])
        _, song_id = _create_library_and_song(pg_session)

        repo.ensure_song_state(song_id, STATE_PROCESSED)
        assert repo.get_song_states(song_id) == {STATE_PROCESSED}

    @pytest.mark.spec("20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes")
    @pytest.mark.spec("20261221-061020-rescanning-a-library-never-resets-the-processing-state-of-songs-it-alrea")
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
    def test_bootstrap_states_creates_canonical(self, pg_session) -> None:
        """bootstrap_states should seed the 16 canonical vertices and no legacy names."""
        repo = SongStateRepository(pg_session)
        # Clear existing states
        pg_session.execute(delete(SongState))
        pg_session.commit()

        repo.bootstrap_states([])

        # Verify the 16 canonical state vertices exist
        result = pg_session.execute(select(SongState))
        states = result.scalars().all()
        assert len(states) == 16
        names = {s.name for s in states}
        assert names == set(ALL_STATE_VERTICES)

        # Verify none of the legacy-only names remain ("written" is now a
        # canonical vertex, so it is legitimately present among the 16).
        legacy_only = {"pending", "tagged", "curated", "error"}
        assert names.isdisjoint(legacy_only)

    @pytest.mark.spec("20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes")
    @pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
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
