"""Tests for search behavior in ``nomarr.facades.tagging``."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.library.song_query_types import TagMatchedSong
from nomarr.facades.tagging import TaggingFacade, TaggingFacadeConfig
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_dataclass import Song
from nomarr.helpers.dataclasses.song_tag_dataclass import TagRef
from nomarr.helpers.dto.library_dto import SearchFilesResult
from nomarr.helpers.song_locator_codec import encode_song_locator

_LIBRARY_UUID = "6313b0d3-d270-47a8-9e0d-21e8255107e3"
_LIBRARY = Library(name="Music", root_path="/music", library_uuid=_LIBRARY_UUID)


def _make_service(*, db: MagicMock | None = None) -> TaggingFacade:
    """Build a minimal TaggingFacade for search tests."""
    return TaggingFacade(
        database=db or MagicMock(),
        cfg=TaggingFacadeConfig(
            models_dir="models",
            namespace="nom",
            version_tag_key="nom:version",
        ),
        pipeline=MagicMock(),
        config_service=MagicMock(),
    )


def _song(normalized_path: str) -> Song:
    return Song(
        path=f"/music/{normalized_path}",
        normalized_path=normalized_path,
        file_size=100,
        modified_time=1000,
        duration_seconds=None,
        chromaprint=None,
        needs_tagging=False,
        tagged=True,
        calibration_hash=None,
        write_claimed_by=None,
        last_tagged_at=None,
        scanned_at=None,
        created_at=1000,
    )


def _locator(normalized_path: str) -> SongIdentity:
    return SongIdentity(
        library=LibraryIdentity(library_uuid=_LIBRARY_UUID, name="Music", root_path="/music"),
        normalized_path=normalized_path,
    )


def _wire_projection(db: MagicMock, songs: list[Song]) -> None:
    """Wire the public carrier projection for the given songs."""
    db.library.list_libraries.return_value = [_LIBRARY]
    by_path = {song.normalized_path: song for song in songs}

    def _resolve(requested: list[SongIdentity]) -> list[Song]:
        return [by_path[r.normalized_path] for r in requested if r.normalized_path in by_path]

    db.library.list_songs_by_identity.side_effect = _resolve


class TestSearchFilesByTag:
    """Tests for ``TaggingFacade.search_songs_by_tag``."""

    @pytest.mark.spec("20261221-061019-library-file-search-exposes-bounded-paginated-metadata-and-tag-filters")
    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves(
        "Outside persistence a song is addressed only by an opaque token encoding its library's UUID and its normalized library-relative path"
    )
    def test_projects_typed_carriers_to_opaque_locator_dtos(self) -> None:
        """Typed ``TagMatchedSong`` carriers project to ``nom1`` locator DTOs.

        The service must not route typed carriers through a dict mapper; each
        ``file_id`` is the opaque locator token and the result shape (total from
        the dedicated count query, forwarded limit/offset) is preserved.
        """
        mock_db = MagicMock()
        first = TagMatchedSong(
            song=_song("one.flac"),
            metadata={"artist": "Artist One", "album": "Album One", "title": "Title One"},
            matched_tag=TagRef(name="genre", value="rock"),
            distance=0.0,
        )
        second = TagMatchedSong(
            song=_song("two.flac"),
            metadata={"artist": "Artist Two", "album": "Album Two", "title": "Title Two"},
            matched_tag=TagRef(name="genre", value="rock"),
            distance=0.5,
        )
        _wire_projection(mock_db, [first.song, second.song])
        service = _make_service(db=mock_db)

        with (
            patch(
                "nomarr.facades.tagging.query.search_songs_by_tag",
                return_value=[first, second],
            ) as mock_search,
            patch(
                "nomarr.facades.tagging.query.count_songs_by_tag",
                return_value=50,
            ) as mock_count,
        ):
            result = service.search_songs_by_tag(
                tag_key="genre",
                target_value="rock",
                limit=25,
                offset=10,
            )

        assert isinstance(result, SearchFilesResult)
        assert result.total == 50
        assert result.limit == 25
        assert result.offset == 10
        assert [song.file_id for song in result.songs] == [
            encode_song_locator(_locator("one.flac")),
            encode_song_locator(_locator("two.flac")),
        ]
        assert all(song.file_id.startswith("nom1") for song in result.songs)
        assert result.songs[0].path == "/music/one.flac"
        assert result.songs[0].artist == "Artist One"
        assert result.songs[0].title == "Title One"
        assert result.songs[0].library_uuid == _LIBRARY_UUID
        assert result.songs[0].tags == []
        mock_search.assert_called_once_with(mock_db, "genre", "rock", 25, 10)
        mock_count.assert_called_once_with(mock_db, "genre", "rock")
        assert result.total != len(result.songs)


class TestTaggedSongDtosBatch:
    @pytest.mark.spec("20261221-102010-a-result-page-resolves-its-songs-locators-with-one-call-one-batch-per-li")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("A result page resolves the locators of all its songs with one call")
    def test_page_resolves_every_locator_in_one_call(self) -> None:
        """Spec: a result page resolves its songs' locators in one batch, not one lookup per song."""
        service = _make_service(db=MagicMock())
        carriers = [
            TagMatchedSong(
                song=_song(f"{name}.flac"), metadata={}, matched_tag=TagRef(name="genre", value="rock"), distance=0.0
            )
            for name in ("a", "b", "c")
        ]
        locators = [_locator(f"{name}.flac") for name in ("a", "b", "c")]
        with patch("nomarr.facades.tagging.query.locators_for_carriers", return_value=locators) as resolve:
            dtos = service._tagged_song_dtos(carriers)

        resolve.assert_called_once_with(service.db, carriers)
        assert [dto.file_id for dto in dtos] == [encode_song_locator(locator) for locator in locators]
