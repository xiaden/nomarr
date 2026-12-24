"""Tests for ``nomarr.facades.metadata``."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from nomarr.facades.metadata import MetadataFacade
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment, TagRef


def _make_service(*, db: MagicMock | None = None) -> MetadataFacade:
    """Build a MetadataFacade with a mock database."""
    return MetadataFacade(db=db or MagicMock())


_LIBRARY = LibraryIdentity(library_uuid="6313b0d3-d270-47a8-9e0d-21e8255107e3")
_S1 = SongIdentity(library=_LIBRARY, normalized_path="songs/one.flac")
_S2 = SongIdentity(library=_LIBRARY, normalized_path="songs/two.flac")
_S3 = SongIdentity(library=_LIBRARY, normalized_path="songs/three.flac")


class TestGetEntity:
    """Tests for get_entity."""

    @pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
    @pytest.mark.proves("it is refused or returns nothing")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_none_when_tag_not_found(self) -> None:
        """Missing tags should surface as None."""
        mock_db = MagicMock()
        service = _make_service(db=mock_db)

        mock_db.library.get_tag.return_value = None
        result = service.get_entity("artist", "Metallica")

        assert result is None
        mock_db.library.get_tag.assert_called_once_with(TagRef(name="artist", value="Metallica"))
        mock_db.library.find_songs_with_tag.assert_not_called()


class TestMetadataTraversal:
    """Tests for natural-ID artist and album traversal."""

    @pytest.mark.spec("20261222-034755-song-listings-and-tag-searches-return-every-match-from-the-library-asked")
    @pytest.mark.proves("orders results the same way every time")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_lists_deduplicated_sorted_albums_for_artist(self) -> None:
        mock_db = MagicMock()
        mock_db.library.find_songs_with_tag.return_value = [MagicMock(), MagicMock()]
        mock_db.library.list_tags_for_song.side_effect = [
            (
                SongTagAssignment(name="album", value="Zeta"),
                SongTagAssignment(name="album", value="Alpha"),
            ),
            (SongTagAssignment(name="album", value="Alpha"),),
        ]
        service = _make_service(db=mock_db)
        with patch(
            "nomarr.facades.metadata.locators_for_carriers",
            return_value=[_S1, _S2],
        ):
            result = service.list_albums_for_artist("Metallica", limit=10)
        assert [album["id"] for album in result] == ["Alpha", "Zeta"]
        # Every song is read: a cut at some number would silently drop albums found only on later songs.
        mock_db.library.find_songs_with_tag.assert_called_once_with(
            TagRef(name="artist", value="Metallica"), limit=None
        )

    @pytest.mark.spec("20261222-034755-song-listings-and-tag-searches-return-every-match-from-the-library-asked")
    @pytest.mark.proves("orders results the same way every time")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_lists_deduplicated_sorted_artists_for_album_with_limit(self) -> None:
        mock_db = MagicMock()
        mock_db.library.find_songs_with_tag.return_value = [MagicMock(), MagicMock()]
        mock_db.library.list_tags_for_song.side_effect = [
            (
                SongTagAssignment(name="artist", value="Zeta"),
                SongTagAssignment(name="artist", value="Alpha"),
            ),
            (),
        ]
        service = _make_service(db=mock_db)
        with patch(
            "nomarr.facades.metadata.locators_for_carriers",
            return_value=[_S3, _S1],
        ):
            result = service.list_artists_for_album("Record", limit=1)
        assert [artist["id"] for artist in result] == ["Alpha"]
        mock_db.library.find_songs_with_tag.assert_called_once_with(TagRef(name="album", value="Record"), limit=None)
