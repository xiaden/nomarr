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

from unittest.mock import MagicMock, call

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

    @pytest.mark.spec("20261223-075510-setting-a-tag-on-a-song-replaces-that-tag-name-s-values-and-keeps-the-so")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("writes exactly the requested values under that name")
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

    @pytest.mark.spec("20261223-075510-setting-a-tag-on-a-song-replaces-that-tag-name-s-values-and-keeps-the-so")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("an empty value list removes only that name")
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

    @pytest.mark.spec("20261223-075510-setting-a-tag-on-a-song-replaces-that-tag-name-s-values-and-keeps-the-so")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("writes exactly the requested values under that name, in the entry's own namespace")
    def test_an_entry_namespace_is_the_namespace_its_values_are_stored_in(self) -> None:
        mock_db = MagicMock()
        song = _song_identity(1)
        mock_db.library.list_song_tags_for_songs.return_value = {}

        set_song_tags_batch(mock_db, [{"song": song, "name": "nom:source", "values": ["X"], "namespace": "nom"}])

        mock_db.library.replace_song_tags.assert_called_once_with(
            song, [SongTagAssignment(name="nom:source", value="X", namespace="nom")]
        )

    @pytest.mark.spec("20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("avoid duplicate target edges, preserve unaffected relations")
    def test_processes_multiple_entries_per_song_with_single_replace(self) -> None:
        mock_db = MagicMock()
        entries = [
            {"song": _song_identity(1), "name": "genre", "values": ["rock"]},
            {"song": _song_identity(1), "name": "mood", "values": ["happy", "bright"]},
            {"song": _song_identity(2), "name": "genre", "values": ["jazz"]},
        ]
        id1 = _song_identity(1)
        id2 = _song_identity(2)
        mock_db.library.list_song_tags_for_songs.return_value = {
            id1: (
                SongTagAssignment(name="genre", value="old"),
                SongTagAssignment(name="year", value=1999, namespace="default"),
            ),
            id2: (SongTagAssignment(name="mood", value="calm", namespace="default"),),
        }

        set_song_tags_batch(mock_db, entries)

        mock_db.library.list_song_tags_for_songs.assert_called_once_with([id1, id2])
        assert mock_db.library.replace_song_tags.call_args_list == [
            call(
                id1,
                [
                    SongTagAssignment(name="year", value=1999, namespace="default"),
                    SongTagAssignment(name="genre", value="rock", namespace="default"),
                    SongTagAssignment(name="mood", value="happy", namespace="default"),
                    SongTagAssignment(name="mood", value="bright", namespace="default"),
                ],
            ),
            call(
                id2,
                [
                    SongTagAssignment(name="mood", value="calm", namespace="default"),
                    SongTagAssignment(name="genre", value="jazz", namespace="default"),
                ],
            ),
        ]


class TestRelinkTagEdges:
    """Tests for relink_tag_edges."""

    @pytest.mark.spec("20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("curation must relink existing song edges idempotently")
    def test_returns_zero_result_when_source_equals_target(self) -> None:
        mock_db = MagicMock()
        tag = TagRef(name="genre", value="rock", namespace="default")

        result = relink_tag_edges(mock_db, tag, tag)

        assert result == RelinkResult(moved=0, skipped=0, source_orphaned=0)
        mock_db.library.relink_tags.assert_not_called()
