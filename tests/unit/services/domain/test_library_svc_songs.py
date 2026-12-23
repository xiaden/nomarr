"""Tests for nomarr.facades.library.songs module."""

from __future__ import annotations

from unittest.mock import MagicMock, call, patch

import pytest

from nomarr.facades.library.songs import LibrarySongsMixin
from nomarr.helpers.constants.file_states import (
    STATE_ERRORED,
    STATE_NOT_ERRORED,
    STATE_NOT_PROCESSED,
    STATE_PROCESSED,
)
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dto.library_dto import FileTag, FileTagsResult, RetryErroredResult
from nomarr.helpers.song_locator_codec import encode_song_locator

_LIBRARY = LibraryIdentity(library_uuid="6313b0d3-d270-47a8-9e0d-21e8255107e3")
_STATE_A = SongIdentity(library=_LIBRARY, normalized_path="songs/a.flac")
_STATE_B = SongIdentity(library=_LIBRARY, normalized_path="songs/b.flac")
_STATE_C = SongIdentity(library=_LIBRARY, normalized_path="songs/c.flac")
_STATE_D = SongIdentity(library=_LIBRARY, normalized_path="songs/d.flac")
_STATE_E = SongIdentity(library=_LIBRARY, normalized_path="songs/e.flac")


class _ConcreteSongsMixin(LibrarySongsMixin):
    """Minimal concrete class for testing the mixin."""

    def __init__(self, db: MagicMock) -> None:
        self.db = db
        self.cfg = MagicMock()


def _make_library() -> Library:
    """Build a domain ``Library`` (natural identity) fixture."""
    return Library(name="Rock Library", root_path="/music")


class TestRetryErroredSongs:
    """Tests for retry_errored_songs."""

    @pytest.mark.spec("20261221-073412-retrying-errored-songs-resets-their-error-and-processed-state")
    @pytest.mark.spec("20261221-173300-every-operation-that-changes-data-reports-what-it-changed")
    @pytest.mark.unit
    @patch("nomarr.facades.library.songs.transition_song_state")
    @patch(
        "nomarr.facades.library.songs.get_errored_song_ids",
        return_value=[_STATE_A, _STATE_B],
    )
    def test_retries_all_errored_when_no_song_ids(
        self,
        mock_get_errored_song_ids: MagicMock,
        mock_transition_song_state: MagicMock,
    ) -> None:
        mock_db = MagicMock()
        mixin = _ConcreteSongsMixin(mock_db)
        library = _make_library()

        result = mixin.retry_errored_songs(library)

        assert result == RetryErroredResult(changed_songs=2, unchanged_songs=0, missing_songs=0)
        mock_get_errored_song_ids.assert_called_once_with(
            mock_db, library, limit=None
        )  # every errored song, not the first 500
        assert mock_transition_song_state.call_args_list == [
            call(
                mock_db,
                [_STATE_A, _STATE_B],
                STATE_ERRORED,
                STATE_NOT_ERRORED,
            ),
            call(
                mock_db,
                [_STATE_A, _STATE_B],
                STATE_PROCESSED,
                STATE_NOT_PROCESSED,
            ),
        ]

    @pytest.mark.spec("20261221-073412-retrying-errored-songs-resets-their-error-and-processed-state")
    @pytest.mark.unit
    @patch("nomarr.facades.library.songs.transition_song_state")
    @patch(
        "nomarr.facades.library.songs.get_errored_song_ids",
        return_value=[_STATE_A, _STATE_B],
    )
    def test_an_empty_selection_retries_nothing(
        self,
        _mock_get_errored_song_ids: MagicMock,
        mock_transition_song_state: MagicMock,
    ) -> None:
        mixin = _ConcreteSongsMixin(MagicMock())

        result = mixin.retry_errored_songs(_make_library(), songs=[])

        assert result == RetryErroredResult(changed_songs=0, unchanged_songs=0, missing_songs=0)
        mock_transition_song_state.assert_not_called()

    @pytest.mark.spec("20261221-073412-retrying-errored-songs-resets-their-error-and-processed-state")
    @pytest.mark.spec("20261221-173300-every-operation-that-changes-data-reports-what-it-changed")
    @pytest.mark.unit
    @patch("nomarr.facades.library.songs.transition_song_state")
    @patch(
        "nomarr.facades.library.songs.get_errored_song_ids",
        return_value=[_STATE_A, _STATE_B, _STATE_C],
    )
    def test_filters_to_specified_song_ids(
        self,
        mock_get_errored_song_ids: MagicMock,
        mock_transition_song_state: MagicMock,
    ) -> None:
        mock_db = MagicMock()
        mixin = _ConcreteSongsMixin(mock_db)
        library = _make_library()

        # D is not in the library; E is there but not errored.
        mock_db.library.list_songs_by_identity.return_value = [
            MagicMock(normalized_path=song.normalized_path) for song in (_STATE_A, _STATE_C, _STATE_E)
        ]

        result = mixin.retry_errored_songs(
            library,
            songs=[_STATE_A, _STATE_C, _STATE_D, _STATE_E],
        )

        assert result == RetryErroredResult(changed_songs=2, unchanged_songs=1, missing_songs=1)

        mock_get_errored_song_ids.assert_called_once_with(
            mock_db, library, limit=None
        )  # every errored song, not the first 500
        assert mock_transition_song_state.call_args_list == [
            call(
                mock_db,
                [_STATE_A, _STATE_C],
                STATE_ERRORED,
                STATE_NOT_ERRORED,
            ),
            call(
                mock_db,
                [_STATE_A, _STATE_C],
                STATE_PROCESSED,
                STATE_NOT_PROCESSED,
            ),
        ]


class TestGetSongTags:
    """Tests for ``LibrarySongsMixin.get_song_tags``."""

    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_opaque_locator_for_semantic_identity(self) -> None:
        """A found song returns ``FileTagsResult`` whose file_id is the opaque locator token."""
        mock_db = MagicMock()
        mixin = _ConcreteSongsMixin(mock_db)
        tag = FileTag(key="genre", value="rock", tag_type="string", is_nomarr=False)

        with patch(
            "nomarr.facades.library.songs.get_song_tags_with_path",
            return_value={"path": "/music/songs/a.flac", "tags": [tag]},
        ) as mock_get_song_tags_with_path:
            result = mixin.get_song_tags(_STATE_A, nomarr_only=True)

        assert result == FileTagsResult(
            file_id=encode_song_locator(_STATE_A),
            path="/music/songs/a.flac",
            tags=[tag],
        )
        assert result.file_id == encode_song_locator(_STATE_A)
        mock_get_song_tags_with_path.assert_called_once_with(mock_db, _STATE_A, nomarr_only=True)
