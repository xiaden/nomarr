"""Tests for ``nomarr.facades.metadata``."""

from __future__ import annotations

from unittest.mock import MagicMock, call, patch

import pytest

from nomarr.facades.metadata import COLLECTION_REL_MAP, MetadataFacade
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment, TagRef
from nomarr.helpers.song_locator_codec import encode_song_locator


def _make_service(*, db: MagicMock | None = None) -> MetadataFacade:
    """Build a MetadataFacade with a mock database."""
    return MetadataFacade(db=db or MagicMock())


_LIBRARY = LibraryIdentity(library_uuid="6313b0d3-d270-47a8-9e0d-21e8255107e3")
_S1 = SongIdentity(library=_LIBRARY, normalized_path="songs/one.flac")
_S2 = SongIdentity(library=_LIBRARY, normalized_path="songs/two.flac")
_S3 = SongIdentity(library=_LIBRARY, normalized_path="songs/three.flac")


class TestCollectionRelMap:
    """Tests for singular collection-to-rel mapping."""

    @pytest.mark.spec("20261221-061056-metadata-browsing-exposes-bounded-read-only-entity-and-relationship-navi")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("The entity collections are a finite allow-list (artist, album, label, genre, year)")
    def test_contains_all_singular_collection_keys(self) -> None:
        """Collection map should expose the expected singular rel values."""
        assert COLLECTION_REL_MAP == {
            "artist": "artist",
            "album": "album",
            "label": "label",
            "genre": "genre",
            "year": "year",
        }


class TestListEntities:
    """Tests for list_entities."""

    @pytest.mark.spec("20261221-061056-metadata-browsing-exposes-bounded-read-only-entity-and-relationship-navi")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("searchable, paginated entity lists with totals")
    def test_passes_through_limit_offset_and_search(self) -> None:
        """Explicit paging and search options should be forwarded to persistence."""
        mock_db = MagicMock()
        listed_tags = [
            {
                "id": "The Artist",
                "value": "The Artist",
                "song_count": 12,
            },
        ]
        service = _make_service(db=mock_db)

        with (
            patch("nomarr.facades.metadata.list_tags_by_name", return_value=listed_tags) as mock_list,
            patch("nomarr.facades.metadata.count_tags_by_name", return_value=1) as mock_count,
        ):
            result = service.list_entities("artist", limit=10, offset=5, search="art")

        assert result == {
            "entities": [
                {
                    "id": "The Artist",
                    "display_name": "The Artist",
                    "song_count": 12,
                },
            ],
            "total": 1,
            "limit": 10,
            "offset": 5,
        }
        mock_list.assert_called_once_with(
            mock_db,
            "artist",
            limit=10,
            offset=5,
            search="art",
        )
        mock_count.assert_called_once_with(mock_db, "artist", search="art")


class TestGetEntity:
    """Tests for get_entity."""

    @pytest.mark.spec("20261221-061056-metadata-browsing-exposes-bounded-read-only-entity-and-relationship-navi")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("entity lookup, and paginated song listings per entity")
    def test_returns_none_when_tag_not_found(self) -> None:
        """Missing tags should surface as None."""
        mock_db = MagicMock()
        service = _make_service(db=mock_db)

        mock_db.library.get_tag.return_value = None
        result = service.get_entity("artist", "Metallica")

        assert result is None
        mock_db.library.get_tag.assert_called_once_with(TagRef(name="artist", value="Metallica"))
        mock_db.library.find_songs_with_tag.assert_not_called()


class TestListSongsForEntity:
    @pytest.mark.spec("20261221-061056-metadata-browsing-exposes-bounded-read-only-entity-and-relationship-navi")
    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("paginated song listings per entity")
    def test_returns_song_ids_and_count_via_flat_api(self) -> None:
        mock_db = MagicMock()
        service = _make_service(db=mock_db)
        songs = [MagicMock(), MagicMock()]
        mock_db.library.find_songs_with_tag.side_effect = [songs, [MagicMock() for _ in range(5)]]
        with patch(
            "nomarr.facades.metadata.locators_for_carriers",
            return_value=[_S1, _S2],
        ):
            result = service.list_songs_for_entity("artist", "Metallica", limit=10, offset=0)
        assert result["song_ids"] == [encode_song_locator(_S1), encode_song_locator(_S2)]
        assert all(isinstance(song_id, str) for song_id in result["song_ids"])
        assert result["total"] == 5
        assert result["limit"] == 10
        assert result["offset"] == 0

    @pytest.mark.spec("20261221-061056-metadata-browsing-exposes-bounded-read-only-entity-and-relationship-navi")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("paginated song listings per entity")
    def test_paging_params_forwarded(self) -> None:
        mock_db = MagicMock()
        service = _make_service(db=mock_db)
        mock_db.library.find_songs_with_tag.side_effect = [[], [MagicMock() for _ in range(100)]]
        result = service.list_songs_for_entity("genre", "Electronic", limit=25, offset=50)
        assert result["limit"] == 25
        assert result["offset"] == 50
        assert mock_db.library.find_songs_with_tag.call_args_list == [
            call(TagRef(name="genre", value="Electronic"), limit=25, offset=50),
            call(TagRef(name="genre", value="Electronic"), limit=None),
        ]


class TestMetadataTraversal:
    """Tests for natural-ID artist and album traversal."""

    @pytest.mark.spec("20261221-061056-metadata-browsing-exposes-bounded-read-only-entity-and-relationship-navi")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("each returning deduplicated entities in display-name order")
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

    @pytest.mark.spec("20261221-061056-metadata-browsing-exposes-bounded-read-only-entity-and-relationship-navi")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("each returning deduplicated entities in display-name order")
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
