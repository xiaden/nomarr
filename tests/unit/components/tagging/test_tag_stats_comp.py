"""Tests for nomarr.components.tagging.tag_stats_comp module.

Library stats read semantic ``Song`` attributes directly and tag
distributions scope by projecting songs to UUID-bearing ``SongIdentity``
locators. No generated id, row, resolver, or ``Song.to_dict`` participates.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.components.tagging.tag_stats_comp import (
    get_genre_distribution,
    get_library_stats,
    get_year_distribution,
)
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_dataclass import Song
from nomarr.helpers.dataclasses.song_tag_dataclass import TagRef, TagUsage

_LIBRARY_UUID = "6313b0d3-d270-4a8e-9e0d-21e8255107e3"
_LIBRARY = Library(name="main", root_path="/music", library_uuid=_LIBRARY_UUID)
_LIBRARY_IDENTITY = LibraryIdentity(library_uuid=_LIBRARY_UUID, name="main", root_path="/music")


def _usage(name: str, value: str | int | float | bool, song_count: int, namespace: str = "") -> TagUsage:
    """Build a domain ``TagUsage`` (typed tag-with-count result)."""
    return TagUsage(identity=TagRef(name=name, value=value, namespace=namespace), song_count=song_count)


def _song(**overrides: object) -> Song:
    base: dict = {
        "path": "/music/song.mp3",
        "normalized_path": "song.mp3",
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


def _locator(normalized_path: str, library: Library | None = None) -> SongIdentity:
    selected = library or _LIBRARY
    return SongIdentity(
        library=LibraryIdentity(
            library_uuid=selected.library_uuid,
            name=selected.name,
            root_path=selected.root_path,
        ),
        normalized_path=normalized_path,
    )


def _wire_projection(db: MagicMock, pairs: list[tuple[Library, list[Song]]]) -> None:
    db.library.list_libraries.return_value = [library for library, _ in pairs]

    def _resolve(requested: list[SongIdentity]) -> list[Song]:
        resolved: list[Song] = []
        for library, songs in pairs:
            by_path = {song.normalized_path: song for song in songs}
            resolved.extend(
                by_path[identity.normalized_path]
                for identity in requested
                if identity.library.library_uuid == library.library_uuid and identity.normalized_path in by_path
            )
        return resolved

    db.library.list_songs_by_identity.side_effect = _resolve


class TestGetLibraryStats:
    """Tests for get_library_stats."""

    @pytest.mark.spec("20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_zero_stats_when_no_files_exist(self) -> None:
        mock_db = MagicMock()
        mock_db.library.song_totals.return_value = (0, 0.0, 0)

        result = get_library_stats(mock_db)

        assert result == {
            "file_count": 0,
            "total_duration_ms": 0,
            "total_file_size_bytes": 0,
            "avg_track_length_ms": 0,
        }
        mock_db.library.song_totals.assert_called_once_with(None)

    @pytest.mark.spec("20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_aggregated_stats_for_files(self) -> None:
        # Spec: stats come from one database aggregate (songs, seconds, bytes), not from loading every song.
        mock_db = MagicMock()
        mock_db.library.song_totals.return_value = (3, 239.5, 3500)

        result = get_library_stats(mock_db)

        assert result == {
            "file_count": 3,
            "total_duration_ms": 239500,
            "total_file_size_bytes": 3500,
            "avg_track_length_ms": pytest.approx(79833.33333333333),
        }
        mock_db.library.song_totals.assert_called_once_with(None)
        mock_db.library.list_songs.assert_not_called()

    @pytest.mark.spec("20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_scoped_stats_read_only_the_named_library(self) -> None:
        mock_db = MagicMock()
        mock_db.library.song_totals.return_value = (1, 120.0, 1000)

        result = get_library_stats(mock_db, library=_LIBRARY)

        assert result["file_count"] == 1
        assert result["total_duration_ms"] == 120000
        mock_db.library.list_libraries.assert_not_called()
        mock_db.library.song_totals.assert_called_once_with(_LIBRARY)


class TestGetYearDistribution:
    """Tests for get_year_distribution."""

    @pytest.mark.spec("20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_year_rows_sorted_descending_and_excludes_zero_counts(self) -> None:
        mock_db = MagicMock()
        mock_db.library.count_tags_filtered.return_value = 5
        mock_db.library.list_tags_with_song_count.return_value = [
            _usage("year", 2019, 2),
            _usage("year", 2021, 1),
            _usage("year", "2020", 3),
            _usage("year", 2022, 0),
            _usage("year", "unknown", 5),
        ]

        result = get_year_distribution(mock_db)

        assert result == [
            {"year": 2021, "count": 1},
            {"year": "2020", "count": 3},
            {"year": 2019, "count": 2},
            {"year": "unknown", "count": 5},
        ]
        mock_db.library.count_tags_filtered.assert_called_once_with(name="year")
        mock_db.library.list_tags_with_song_count.assert_called_once_with(name="year", limit=5, offset=0)

    @pytest.mark.spec("20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_scoped_distribution_uses_locator_projection(self) -> None:
        other_library = Library(name="other", root_path="/other", library_uuid="aaaaaaaa-1111-4bbb-8ccc-222222222222")
        mock_db = MagicMock()
        mock_db.library.count_tags_filtered.return_value = 1
        year_identity = TagRef(name="year", value=2021)
        mock_db.library.list_tags_with_song_count.return_value = [_usage("year", 2021, 2)]
        in_library = _song(normalized_path="a.mp3")
        out_of_library = _song(normalized_path="z.mp3")
        mock_db.library.find_songs_with_tag.return_value = (in_library, out_of_library)
        _wire_projection(mock_db, [(_LIBRARY, [in_library]), (other_library, [out_of_library])])

        result = get_year_distribution(mock_db, library=_LIBRARY)

        assert result == [{"year": 2021, "count": 1}]
        mock_db.library.find_songs_with_tag.assert_called_once_with(year_identity, limit=None)


class TestGetGenreDistribution:
    """Tests for get_genre_distribution."""

    @pytest.mark.spec("20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_rows_sorted_by_count_desc_then_genre_and_respects_limit(self) -> None:
        mock_db = MagicMock()
        mock_db.library.count_tags_filtered.return_value = 4
        mock_db.library.list_tags_with_song_count.return_value = [
            _usage("genre", "Rock", 2),
            _usage("genre", "Jazz", 5),
            _usage("genre", "Blues", 4),
            _usage("genre", 123, 0),
        ]

        result = get_genre_distribution(mock_db, limit=2)

        assert result == [
            {"genre": "Jazz", "count": 5},
            {"genre": "Blues", "count": 4},
        ]
        mock_db.library.count_tags_filtered.assert_called_once_with(name="genre")
        mock_db.library.list_tags_with_song_count.assert_called_once_with(name="genre", limit=4, offset=0)

    @pytest.mark.spec("20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_scoped_distribution_uses_locator_projection(self) -> None:
        other_library = Library(name="other", root_path="/other", library_uuid="aaaaaaaa-1111-4bbb-8ccc-222222222222")
        mock_db = MagicMock()
        mock_db.library.count_tags_filtered.return_value = 1
        genre_identity = TagRef(name="genre", value="Rock")
        mock_db.library.list_tags_with_song_count.return_value = [_usage("genre", "Rock", 3)]
        in_library = _song(normalized_path="a.mp3")
        out_of_library = _song(normalized_path="z.mp3")
        mock_db.library.find_songs_with_tag.return_value = (in_library, out_of_library)
        _wire_projection(mock_db, [(_LIBRARY, [in_library]), (other_library, [out_of_library])])

        result = get_genre_distribution(mock_db, library=_LIBRARY)

        assert result == [{"genre": "Rock", "count": 1}]
        mock_db.library.find_songs_with_tag.assert_called_once_with(genre_identity, limit=None)
