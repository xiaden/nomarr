"""Tests for ``nomarr.components.library.library_song_query_comp``.

These exercise the typed semantic query boundary that F landed in P1: public helpers
return semantic ``Song`` / ``SongStateCandidate`` values, typed carriers
(``HydratedSong``/``TaggedSong``/``StateTaggedSong``/``RecentSong``/``TagMatchedSong``/
``TrackSong``), or scalar/aggregate values — never row-shaped documents. The facade is
mocked at the boundary with canned semantic values (per nomarr-testing); persistence
semantics (SQL/paging internals/FK behavior) are owned by the persistence layer and are not duplicated
here.
"""

from __future__ import annotations

import uuid
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.library.library_song_query_comp import (
    get_library_counts,
    get_library_stats,
    get_recently_processed,
    get_tagged_file_paths,
    get_tracks_for_matching,
    list_songs,
    search_songs_with_tags,
)
from nomarr.components.library.song_query_types import (
    HydratedSong,
    RecentSong,
)
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_dataclass import Song
from nomarr.helpers.dataclasses.song_state_candidate_dataclass import SongStateCandidate
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment

MUSIC = LibraryIdentity(library_uuid="2621ebfb-71ff-5168-a812-5342ca310e8c", name="music", root_path="/music")
VAULT = LibraryIdentity(library_uuid="eb6bc02b-f253-5146-ae58-ece0bb02e9ee", name="vault", root_path="/vault")
MUSIC_LIB = Library(library_uuid="2621ebfb-71ff-5168-a812-5342ca310e8c", name="music", root_path="/music")
VAULT_LIB = Library(library_uuid="eb6bc02b-f253-5146-ae58-ece0bb02e9ee", name="vault", root_path="/vault")


def _db() -> MagicMock:
    db = MagicMock()
    db.library = MagicMock()
    return db


def _song(normalized_path: str, *, root_path: str = "/music", tagged: bool = True, **overrides: object) -> Song:
    """Build a semantic ``Song`` (no generated ids) for one library root."""
    base: dict[str, object] = {
        "path": f"{root_path}/{normalized_path}",
        "normalized_path": normalized_path,
        "file_size": 0,
        "modified_time": 0,
        "duration_seconds": None,
        "chromaprint": None,
        "needs_tagging": False,
        "tagged": tagged,
        "calibration_hash": None,
        "write_claimed_by": None,
        "last_tagged_at": None,
        "scanned_at": None,
        "created_at": 0,
    }
    base.update(overrides)
    return Song(**base)  # type: ignore[arg-type]


def _identity(library: LibraryIdentity, normalized_path: str) -> SongIdentity:
    return SongIdentity(library=library, normalized_path=normalized_path)


def _tag(name: str, value: object, namespace: str = "default") -> SongTagAssignment:
    return SongTagAssignment(name=name, value=value, namespace=namespace)


def _tags_by_name(songs: list[Song]) -> dict[SongIdentity, tuple[SongTagAssignment, ...]]:
    """Default: every song carries its artist/album/title from its file name words."""
    out: dict[SongIdentity, tuple[SongTagAssignment, ...]] = {}
    for song in songs:
        stem = song.normalized_path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        out[_identity(MUSIC, song.normalized_path)] = (_tag("title", stem),)
    return out


def _candidate(song: Song, *, states: tuple[str, ...] = ("processed",)) -> SongStateCandidate:
    name = song.path.split("/")[1] if len(song.path) > 1 else "music"
    root_path = song.path.rsplit("/", 1)[0]
    lib = LibraryIdentity(
        library_uuid=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{name}\x00{root_path}")),
        name=name,
        root_path=root_path,
    )
    identity = SongIdentity(library=lib, normalized_path=song.normalized_path)
    return SongStateCandidate(identity=identity, song=song, states=states)


# ─────────────────────────────────────────────────────────────────────────
# locator projections
# ─────────────────────────────────────────────────────────────────────────


# ─────────────────────────────────────────────────────────────────────────
# path lookup / single-song lookups
# ─────────────────────────────────────────────────────────────────────────


# ─────────────────────────────────────────────────────────────────────────
# listing / filtering / ordering / paging / cross-library
# ─────────────────────────────────────────────────────────────────────────


class TestListSongs:
    @pytest.mark.spec("20261221-061019-library-file-search-exposes-bounded-paginated-metadata-and-tag-filters")
    @pytest.mark.unit
    def test_scoped_listing_hydrates_and_pages_with_total_before_slice(self) -> None:
        db = _db()
        songs = [_song("a.flac"), _song("b.flac"), _song("c.flac")]
        db.library.list_songs.return_value = songs
        db.library.list_song_tags_for_songs.return_value = _tags_by_name(songs)
        page, total = list_songs(db, limit=2, offset=0, library=MUSIC_LIB)
        assert total == 3
        assert len(page) == 2
        assert all(isinstance(row, HydratedSong) for row in page)
        assert {row.song.normalized_path for row in page} == {"a.flac", "b.flac"}

    @pytest.mark.spec("20261221-061019-library-file-search-exposes-bounded-paginated-metadata-and-tag-filters")
    @pytest.mark.unit
    def test_exact_derived_artist_and_album_filter(self) -> None:
        db = _db()
        song_a = _song("a.flac")
        song_b = _song("b.flac")
        db.library.list_songs.return_value = [song_a, song_b]
        db.library.list_song_tags_for_songs.return_value = {
            _identity(MUSIC, "a.flac"): (_tag("artist", "Alpha"), _tag("album", "One")),
            _identity(MUSIC, "b.flac"): (_tag("artist", "Beta"), _tag("album", "Two")),
        }
        page, total = list_songs(db, artist="Alpha", album="One", library=MUSIC_LIB)
        assert total == 1
        assert [row.song for row in page] == [song_a]
        # exact match: substring/different-case does not pass
        page, total = list_songs(db, artist="alpha", library=MUSIC_LIB)
        assert total == 0

    @pytest.mark.spec("20261221-061019-library-file-search-exposes-bounded-paginated-metadata-and-tag-filters")
    @pytest.mark.unit
    def test_deterministic_order_casefold_missing_last(self) -> None:
        db = _db()
        s_b = _song("b.flac")
        s_a = _song("a.flac")
        s_c = _song("c.flac")
        db.library.list_songs.return_value = [s_b, s_a, s_c]
        db.library.list_song_tags_for_songs.return_value = {
            _identity(MUSIC, "b.flac"): (_tag("artist", "alpha"), _tag("album", "A")),
            _identity(MUSIC, "a.flac"): (_tag("artist", "Zed"), _tag("album", "B")),
            # s_c has no artist → must sort last
            _identity(MUSIC, "c.flac"): (_tag("album", "Z"),),
        }
        page, _total = list_songs(db, limit=10, library=MUSIC_LIB)
        # casefolded alpha < zed; artist-missing (c) sorts last
        assert [row.song.normalized_path for row in page] == ["b.flac", "a.flac", "c.flac"]

    @pytest.mark.spec("20261221-061019-library-file-search-exposes-bounded-paginated-metadata-and-tag-filters")
    @pytest.mark.unit
    def test_cross_library_paging_offset(self) -> None:
        db = _db()
        songs = [_song(f"{i}.flac") for i in range(5)]
        db.library.list_libraries.return_value = [MUSIC_LIB]
        db.library.list_songs.return_value = songs
        db.library.list_song_tags_for_songs.return_value = _tags_by_name(songs)
        page, total = list_songs(db, limit=2, offset=2)
        assert total == 5
        assert len(page) == 2


# ─────────────────────────────────────────────────────────────────────────
# path/derived listings and state reads
# ─────────────────────────────────────────────────────────────────────────


# ─────────────────────────────────────────────────────────────────────────
# tag search / typed tag outputs
# ─────────────────────────────────────────────────────────────────────────


class TestTagSearch:
    @pytest.mark.spec("20261221-061019-library-file-search-exposes-bounded-paginated-metadata-and-tag-filters")
    @pytest.mark.unit
    def test_search_songs_with_tags_tagged_only_intersects_processed(self) -> None:
        db = _db()
        s1 = _song("a.flac")
        s2 = _song("b.flac")
        db.library.find_songs_with_tag_pattern.return_value = (s1, s2)
        processed = _candidate(s1)
        db.library.list_songs_with_state.return_value = [processed]
        db.library.list_songs_by_identity.return_value = [s1]
        db.library.list_song_tags_for_songs.return_value = {
            _identity(MUSIC, "a.flac"): (_tag("title", "A"),),
        }
        page, total = search_songs_with_tags(db, tagged_only=True)
        assert total == 1
        assert page[0].song.normalized_path == "a.flac"


# ─────────────────────────────────────────────────────────────────────────
# recent activity / typed track outputs
# ─────────────────────────────────────────────────────────────────────────


class TestRecentAndTracks:
    @pytest.mark.spec("20261221-061057-song-tag-activity-timestamps-support-recent-tag-status-and-velocity-quer")
    @pytest.mark.unit
    def test_get_recently_processed_orders_by_activity(self) -> None:
        db = _db()
        newest = _candidate(_song("new.flac", last_tagged_at=5000))
        oldest = _candidate(_song("old.flac", scanned_at=1000))
        db.library.list_songs_with_state.return_value = [newest, oldest]
        db.library.list_song_tags_for_songs.return_value = {
            newest.identity: (_tag("title", "new"),),
            oldest.identity: (_tag("title", "old"),),
        }
        result = get_recently_processed(db, limit=1)
        assert len(result) == 1
        assert isinstance(result[0], RecentSong)
        assert result[0].candidate.song.normalized_path == "new.flac"
        assert result[0].activity_event == "tagged"

    @pytest.mark.spec("20261221-061056-streaming-playlist-imports-produce-reviewable-library-scoped-m3u-playlis")
    @pytest.mark.unit
    def test_get_tracks_for_matching_enumerates_beyond_one_page_all_libraries(self) -> None:
        db = _db()
        songs = [_song(f"track{i:04d}.flac") for i in range(1001)]
        db.library.list_libraries.return_value = [MUSIC_LIB]
        # Limit-honoring side effect (mandatory): it reproduces the page bound so the
        # test can actually fail before the exhaustive-enumeration fix. A bare
        # ``return_value=[...]`` cannot truncate and would never go red.
        db.library.list_tracks_for_matching.side_effect = lambda _library, *, limit=None: (
            songs[:limit] if limit is not None else list(songs)
        )
        db.library.list_song_tags_for_songs.return_value = {}

        result = get_tracks_for_matching(db)

        assert len(result) == 1001
        assert result[-1].song.normalized_path == "track1000.flac"

    @pytest.mark.spec("20261221-061056-streaming-playlist-imports-produce-reviewable-library-scoped-m3u-playlis")
    @pytest.mark.unit
    def test_get_tracks_for_matching_enumerates_beyond_one_page_scoped(self) -> None:
        db = _db()
        songs = [_song(f"track{i:04d}.flac") for i in range(1001)]
        db.library.list_tracks_for_matching.side_effect = lambda _library, *, limit=None: (
            songs[:limit] if limit is not None else list(songs)
        )
        db.library.list_song_tags_for_songs.return_value = {}

        result = get_tracks_for_matching(db, library=MUSIC_LIB)

        assert len(result) == 1001
        assert result[-1].song.normalized_path == "track1000.flac"
        # Explicit exhaustive contract: the scoped branch must pass no bound at all.
        assert db.library.list_tracks_for_matching.call_args.kwargs.get("limit", "absent") is None

    @pytest.mark.spec("20261221-061056-streaming-playlist-imports-produce-reviewable-library-scoped-m3u-playlis")
    @pytest.mark.unit
    @pytest.mark.proves("Matching must prefer an exact ISRC match")
    def test_a_songs_isrc_for_matching_is_its_default_namespace_isrc_tag(self) -> None:
        db = _db()
        song = _song("track.flac")
        db.library.list_libraries.return_value = [MUSIC_LIB]
        db.library.list_tracks_for_matching.return_value = [song]
        identity = SongIdentity(library=MUSIC, normalized_path="track.flac")
        db.library.list_song_tags_for_songs.return_value = {
            identity: (
                SongTagAssignment(name="isrc", value="GBAAA0000001", namespace="default"),
                SongTagAssignment(name="isrc", value="OLD", namespace="nom"),
            )
        }

        result = get_tracks_for_matching(db)

        assert [track.isrc for track in result] == ["GBAAA0000001"]


# ─────────────────────────────────────────────────────────────────────────
# folder / state-annotation carriers
# ─────────────────────────────────────────────────────────────────────────


# ─────────────────────────────────────────────────────────────────────────
# aggregates, malformed/empty, resilience, no resurrection
# ─────────────────────────────────────────────────────────────────────────


class TestAggregatesAndResilience:
    @pytest.mark.spec("20261221-102010-library-list-counts-and-scoped-library-statistics-are-database-aggregate")
    @pytest.mark.unit
    def test_get_library_stats_scoped(self) -> None:
        # Spec: library stats are aggregated in the database (one totals query, distinct artist/album
        # counts within the library), never by loading every song and its tags.
        db = _db()
        db.library.song_totals.return_value = (1, 10.0, 100)
        db.library.count_distinct_values_in_library.side_effect = lambda name, _library: {"artist": 1, "album": 1}[name]
        with patch("nomarr.components.library.library_song_query_comp.count_untagged_files", return_value=0):
            stats = get_library_stats(db, library=MUSIC_LIB)
        assert stats["total_files"] == 1
        assert stats["total_artists"] == 1
        assert stats["total_albums"] == 1
        assert stats["total_duration"] == 10.0
        assert stats["total_size"] == 100
        assert stats["needs_tagging_count"] == 0
        db.library.song_totals.assert_called_once_with(MUSIC_LIB)
        db.library.list_songs.assert_not_called()
        db.library.list_song_tags_for_songs.assert_not_called()

    @pytest.mark.spec("20261221-102010-library-list-counts-and-scoped-library-statistics-are-database-aggregate")
    @pytest.mark.unit
    def test_get_library_counts(self) -> None:
        # Spec: the library list is polled by the UI; its counts come from two COUNT
        # queries, never from loading every song (that took ~0.7 s and 16% of Nomarr's CPU).
        db = _db()
        db.library.list_libraries.return_value = [MUSIC_LIB]
        db.library.count_songs_for_library.return_value = 46464
        db.library.count_library_folders.return_value = 10231
        counts = get_library_counts(db)
        assert counts["music"] == {"file_count": 46464, "folder_count": 10231}
        db.library.list_songs.assert_not_called()

    @pytest.mark.spec("20261222-034800-persistence-is-synchronous-with-one-session-per-thread-and-translates-st")
    @pytest.mark.unit
    def test_database_state_error_propagates_typed_and_never_becomes_row(self, song_state_contract) -> None:
        # Facade raising the canonical typed error must not be swallowed into a
        # None/row/None-keyed result; it propagates deterministically.
        db = _db()
        db.library.list_songs_with_state.side_effect = song_state_contract.DatabaseStateError("boom")
        with pytest.raises(song_state_contract.DatabaseStateError):
            get_tagged_file_paths(db)


# ─────────────────────────────────────────────────────────────────────────
# scalar helpers
# ─────────────────────────────────────────────────────────────────────────
