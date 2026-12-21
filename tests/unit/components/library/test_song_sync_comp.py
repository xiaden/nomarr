"""Tests for nomarr.components.library.song_sync_comp module."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.library.song_sync_comp import mark_song_processed
from nomarr.helpers.constants.file_states import STATE_NOT_PROCESSED, STATE_PROCESSED
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_dataclass import Song


def _song(normalized_path: str = "song.flac") -> SongIdentity:
    """Semantic locator used to address a song at the component boundary."""
    return SongIdentity(
        library=LibraryIdentity(library_uuid="691ebf37-b1e4-5244-a9c0-4758c39eaab6", name="Test Library"),
        normalized_path=normalized_path,
    )


def _semantic_song(normalized_path: str = "song.flac") -> Song:
    return Song(
        path=f"/music/{normalized_path}",
        normalized_path=normalized_path,
        file_size=1,
        modified_time=1,
        duration_seconds=None,
        chromaprint=None,
        needs_tagging=True,
        is_valid=True,
        tagged=False,
        calibration_hash=None,
        write_claimed_by=None,
        last_tagged_at=None,
        scanned_at=None,
        created_at=1,
    )


class TestMarkFileTagged:
    """Tests for mark_song_processed delegation."""

    @pytest.mark.spec("20261221-061057-song-tag-activity-timestamps-support-recent-tag-status-and-velocity-quer")
    @pytest.mark.spec("20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes")
    @pytest.mark.unit
    @patch("nomarr.components.library.song_sync_comp.persist_last_tagged_at")
    @patch("nomarr.components.library.song_sync_comp.transition_song_state")
    def test_delegates_to_state_transition_and_timestamp_update(
        self,
        mock_transition_file_state: MagicMock,
        mock_persist_last_tagged_at: MagicMock,
    ) -> None:
        mock_db = MagicMock()
        song = _song()

        mark_song_processed(mock_db, song)

        mock_transition_file_state.assert_called_once_with(
            mock_db,
            [song],
            STATE_NOT_PROCESSED,
            STATE_PROCESSED,
        )
        mock_persist_last_tagged_at.assert_called_once_with(mock_db, song)
