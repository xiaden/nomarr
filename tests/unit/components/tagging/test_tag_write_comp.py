"""Tests for nomarr.components.tagging.tag_write_comp module.

Rewrite: asserts the migrated domain-facing API. All writes route
through the sealed ``LibraryTagsDb`` facade using ``SongIdentity`` /
``TagRef`` and typed ``SongTagAssignment`` commands / ``RelinkResult`` results.
The component accepts semantic song locators directly; no numeric song bridge
is used. The
deleted ``find_or_create_tag`` and raw replacement-dict/edge-scan behavior are
gone from this layer.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.components.tagging.tag_write_comp import (
    relink_tag_edges,
    set_song_tags,
    set_song_tags_batch,
)
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_tag_dataclass import RelinkResult, SongTagAssignment, TagRef


def _song_identity(song_id: int) -> SongIdentity:
    return SongIdentity(
        library=LibraryIdentity(library_uuid="6313b0d3-d270-57a8-9e0d-21e8255107e3", name="Music", root_path="/music"),
        normalized_path=f"song{song_id}.mp3",
    )


class TestSetSongTags:
    """Tests for set_song_tags."""

    @pytest.mark.spec("20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi")
    @pytest.mark.proves("a change to one kind of data leaves the others alone")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_replaces_requested_tag_name_and_keeps_other_tags(self) -> None:
        mock_db = MagicMock()
        song_identity = _song_identity(1)
        mock_db.library.list_tags_for_song.return_value = (
            SongTagAssignment(name="genre", value="old"),
            SongTagAssignment(name="mood", value="happy", namespace="default"),
        )

        set_song_tags(mock_db, song_identity, "genre", ["rock"])

        mock_db.library.list_tags_for_song.assert_called_once_with(song_identity)
        mock_db.library.replace_song_tags.assert_called_once_with(
            song_identity,
            [
                SongTagAssignment(name="mood", value="happy", namespace="default"),
                SongTagAssignment(name="genre", value="rock", namespace="default"),
            ],
        )

    @pytest.mark.spec("20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi")
    @pytest.mark.proves("a change to one kind of data leaves the others alone")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_empty_values_remove_only_requested_name(self) -> None:
        mock_db = MagicMock()
        song_identity = _song_identity(1)
        mock_db.library.list_tags_for_song.return_value = (
            SongTagAssignment(name="genre", value="old"),
            SongTagAssignment(name="mood", value="happy", namespace="default"),
        )

        set_song_tags(mock_db, song_identity, "genre", [])

        mock_db.library.replace_song_tags.assert_called_once_with(
            song_identity,
            [SongTagAssignment(name="mood", value="happy", namespace="default")],
        )


class TestSetSongTagsBatch:
    """Tests for set_song_tags_batch."""

    @pytest.mark.spec("20261221-073411-a-stored-tag-is-an-identity-of-namespace-name-and-value-with-no-per-song")
    @pytest.mark.proves("A tag is exactly namespace, name and value.")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_an_entry_namespace_is_the_namespace_its_values_are_stored_in(self) -> None:
        mock_db = MagicMock()
        song = _song_identity(1)
        mock_db.library.list_song_tags_for_songs.return_value = {}

        set_song_tags_batch(mock_db, [{"song": song, "name": "nom:source", "values": ["X"], "namespace": "nom"}])

        mock_db.library.replace_song_tags.assert_called_once_with(
            song, [SongTagAssignment(name="nom:source", value="X", namespace="nom")]
        )


class TestRelinkTagEdges:
    """Tests for relink_tag_edges."""

    @pytest.mark.spec("20261221-101950-a-refused-or-failed-write-changes-nothing")
    @pytest.mark.proves("Writes are idempotent: repeating one is safe and ends in the same state.")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_zero_result_when_source_equals_target(self) -> None:
        mock_db = MagicMock()
        tag = TagRef(name="genre", value="rock", namespace="default")

        result = relink_tag_edges(mock_db, tag, tag)

        assert result == RelinkResult(moved=0, skipped=0, source_orphaned=0)
        mock_db.library.relink_tags.assert_not_called()
