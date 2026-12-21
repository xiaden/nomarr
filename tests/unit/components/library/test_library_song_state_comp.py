"""Tests for ``nomarr.components.library.library_song_state_comp``.

Every state read/write is exercised through the typed locator boundary:
``db.library.list_songs_with_state(...) -> list[SongStateCandidate]``,
``db.app.song_state_membership(s)``, ``db.app.transition_song_states``,
``db.app.set_song_state`` and ``db.app.initialize_song_states``. No test
pins a generated ``songs.id``, a raw row/dict ``Song``, or a resolver.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.components.library.library_song_state_comp import (
    get_songs_with_incomplete_tags,
    transition_song_state,
)
from nomarr.helpers.constants.file_states import (
    STATE_CALIBRATED,
    STATE_NOT_PROCESSED,
    STATE_WRITTEN,
)
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_dataclass import Song
from nomarr.helpers.dataclasses.song_state_candidate_dataclass import SongStateCandidate
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment
from nomarr.helpers.dataclasses.worker_claim_dataclass import WorkerClaim, WorkerClaimIdentity

LIBRARY_UUID = "6313b0d3-d270-57a8-9e0d-21e8255107e3"


def _library(name: str = "Music", root_path: str = "/music", **overrides: object) -> Library:
    """Build a persisted ``Library`` carrying its immutable ``library_uuid``."""
    base: dict = {"name": name, "root_path": root_path, "library_uuid": LIBRARY_UUID}
    base.update(overrides)
    return Library(**base)


def _lib_identity(library: Library | None = None) -> LibraryIdentity:
    """Return the ``LibraryIdentity`` a state read scopes by."""
    lib = library or _library()
    return LibraryIdentity(lib.library_uuid, lib.name, lib.root_path)


def _song(normalized_path: str = "song.mp3", **overrides: object) -> Song:
    """Build a minimal semantic ``Song`` (no generated id/library_id/folder_id)."""
    base: dict = {
        "path": f"/music/{normalized_path}",
        "normalized_path": normalized_path,
        "file_size": 100,
        "modified_time": 1000,
        "duration_seconds": None,
        "chromaprint": None,
        "needs_tagging": False,
        "is_valid": True,
        "tagged": False,
        "calibration_hash": None,
        "write_claimed_by": None,
        "last_tagged_at": None,
        "scanned_at": None,
        "created_at": 1000,
    }
    base.update(overrides)
    return Song(**base)


def _candidate(
    normalized_path: str = "song.mp3",
    *,
    library: Library | None = None,
    states: tuple[str, ...] = ("hydrated", "processed"),
) -> SongStateCandidate:
    """Build a typed ``SongStateCandidate`` whose locator and song agree on path."""
    lib = library or _library()
    song = _song(normalized_path)
    return SongStateCandidate(
        identity=SongIdentity(library=_lib_identity(lib), normalized_path=song.normalized_path),
        song=song,
        states=tuple(sorted(set(states))),
    )


def _claim(normalized_path: str) -> WorkerClaim:
    """Build an untyped domain claim addressed by a semantic locator."""
    return WorkerClaim(
        identity=WorkerClaimIdentity(
            song=SongIdentity(library=_lib_identity(), normalized_path=normalized_path),
            worker_id="worker",
            claim_type=None,
        ),
        claimed_at_ms=0,
    )


def _make_mock_db() -> MagicMock:
    """Wire a ``MagicMock`` to the typed state-read/intent boundaries."""
    mock_db = MagicMock()
    mock_db.library.list_songs_with_state.return_value = []
    mock_db.library.list_songs.return_value = []
    mock_db.library.list_libraries.return_value = []
    mock_db.library.list_song_tags_for_songs.return_value = {}
    mock_db.app.song_state_membership.return_value = set()
    mock_db.app.song_state_memberships.return_value = {}
    mock_db.app.list_claims.return_value = []
    mock_db.app.count_songs_with_state.return_value = 0
    return mock_db


class TestIncompleteTags:
    """Tests for ``get_songs_with_incomplete_tags()``."""

    @staticmethod
    def _assignment(name: str) -> SongTagAssignment:
        return SongTagAssignment(name=name, value="x", namespace="nom")

    # Spec: a song is incomplete only when it carries none of the heads' share tags. Matching an older naming
    # scheme flagged all 45,827 written songs on the user's library (2026-12-20) and auto-repair re-queued
    # every one for writing; an instrumental lacking only the vocal-pitch share (1,715 songs) is complete.
    @pytest.mark.spec("20261221-073411-library-tag-validation-expects-a-share-tag-for-each-head-that-has-a-shar")
    @pytest.mark.unit
    def test_only_songs_with_none_of_the_expected_tags_are_incomplete(self) -> None:
        mock_db = _make_mock_db()
        expected_heads = [
            {"head_key": "effnet:mood_happy", "tag_name": "nom:share-happy"},
            {"head_key": "musicnn:gender", "tag_name": "nom:share-high-pitch-vocal"},
        ]
        instrumental = _candidate("instrumental.mp3", states=(STATE_WRITTEN,))
        bare = _candidate("bare.mp3", states=(STATE_WRITTEN,))
        mock_db.library.list_songs_with_state.return_value = [instrumental, bare]
        mock_db.library.list_song_tags_for_songs.return_value = {
            instrumental.identity: (self._assignment("nom:share-happy"), self._assignment("nom:mood-loose")),
            bare.identity: (self._assignment("nom:mood-loose"),),
        }

        result = get_songs_with_incomplete_tags(mock_db, expected_heads, namespace_prefix="nom:")

        assert [r.identity for r in result] == [bare.identity]
        assert result[0].song == bare.song
        assert (result[0].matched_count, result[0].missing_count) == (0, 2)
        assert result[0].missing_heads == ("effnet:mood_happy", "musicnn:gender")
        mock_db.library.list_songs_with_state.assert_called_once_with(STATE_WRITTEN, library=None)
        mock_db.library.list_song_tags_for_songs.assert_called_once_with(
            [instrumental.identity, bare.identity],
            name_starts_with="nom:",
        )


class TestTransitionFileState:
    """Tests for ``transition_song_state()``."""

    @pytest.mark.spec("20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes")
    @pytest.mark.unit
    def test_raises_value_error_for_invalid_axis_pair_without_touching_facade(self) -> None:
        mock_db = _make_mock_db()

        with pytest.raises(ValueError):
            transition_song_state(mock_db, [_candidate("a.mp3").identity], STATE_NOT_PROCESSED, STATE_CALIBRATED)

        mock_db.app.transition_song_states.assert_not_called()
