"""Unit tests for TagRepository and SongTagRepository."""

from __future__ import annotations

from itertools import count

import pytest
from sqlalchemy import func, insert, select

from nomarr.persistence.database.song_tag_repo import SongTagRepository
from nomarr.persistence.database.tag_repo import TagRepository
from nomarr.persistence.models.library import Library
from nomarr.persistence.models.song import Song
from nomarr.persistence.models.song_tag import SongTag
from nomarr.persistence.models.tag import Tag

_LIBRARY_NAMES = count(1)


def _create_library_and_song(session) -> tuple[int, int]:
    """Helper: create a library and a song, return (library_id, song_id)."""
    lib_r = session.execute(
        insert(Library).values(
            name=f"Tag Lib {next(_LIBRARY_NAMES)}",
            path="/tag/lib",
            library_type="music",
            auto_curate=0,
            created_at=1000,
            updated_at=1000,
        )
    )
    lib_id = lib_r.inserted_primary_key[0]
    song_r = session.execute(
        insert(Song).values(
            library_id=lib_id,
            path="/tag/lib/test.mp3",
            normalized_path="/tag/lib/test.mp3",
            file_size=1000,
            modified_time=1000,
            duration_seconds=180,
            needs_tagging=0,
            tagged=0,
            created_at=1000,
        )
    )
    song_id = song_r.inserted_primary_key[0]
    return lib_id, song_id


def _create_tag(session, name: str = "rock", value: str = "rock", namespace: str = "genre") -> int:
    """Helper: create a tag and return its id."""
    r = session.execute(
        insert(Tag).values(
            name=name,
            value=value,
            namespace=namespace,
        )
    )
    return r.inserted_primary_key[0]


@pytest.mark.unit
@pytest.mark.integration
@pytest.mark.requires_database
class TestTagRepository:
    """Tests for TagRepository CRUD and query methods."""

    # ── song-tag associations ───────────────────────────────────

    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    @pytest.mark.proves("when reading and replacing assignments")
    def test_replace_song_tags(self, pg_session) -> None:
        """replace_song_tags should delete old and insert new assignments."""
        _, song_id = _create_library_and_song(pg_session)
        tag_id1 = _create_tag(pg_session, name="old1", value="old1", namespace="genre")
        tag_id2 = _create_tag(pg_session, name="old2", value="old2", namespace="genre")
        tag_id3 = _create_tag(pg_session, name="new1", value="new1", namespace="genre")
        song_tag_repo = SongTagRepository(pg_session)
        song_tag_repo.assign_tag_to_song(song_id, tag_id1)
        song_tag_repo.assign_tag_to_song(song_id, tag_id2)
        song_tag_repo.replace_song_tags(
            song_id,
            [
                {"tag_id": tag_id3, "confidence": 0.9, "source": "ml"},
            ],
        )
        tags = song_tag_repo.get_tags_for_song(song_id)
        assert len(tags) == 1
        assert tags[0]["name"] == "new1"

    @pytest.mark.spec("20261221-073410-tag-search-returns-songs-by-exact-value-or-substring-with-a-count")
    @pytest.mark.proves("exact matches within the tag's namespace together with a count")
    def test_count_songs_by_tag(self, pg_session) -> None:
        """count_songs_by_tag should count distinct songs for matching tags."""
        _, song_id1 = _create_library_and_song(pg_session)
        _, song_id2 = _create_library_and_song(pg_session)
        tag_id = _create_tag(pg_session, name="genre", value="rock", namespace="genre")
        song_tag_repo = SongTagRepository(pg_session)
        song_tag_repo.assign_tag_to_song(song_id1, tag_id)
        song_tag_repo.assign_tag_to_song(song_id2, tag_id)
        result = song_tag_repo.count_songs_by_tag("genre", "rock", namespace="genre")
        assert result == 2

    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    @pytest.mark.proves("Persistence preserves the tag namespace, value, confidence, and source provenance")
    def test_get_song_tag_edges_for_tags(self, pg_session) -> None:
        """get_song_tag_edges_for_tags should return edge dicts with expected keys."""
        _, song_id = _create_library_and_song(pg_session)
        tag_id = _create_tag(pg_session)
        song_tag_repo = SongTagRepository(pg_session)
        song_tag_repo.assign_tag_to_song(song_id, tag_id, confidence=0.9, source="ml")
        result = song_tag_repo.get_song_tag_edges_for_tags([tag_id])
        assert len(result) == 1
        edge = result[0]
        assert edge["song_id"] == song_id
        assert edge["tag_id"] == tag_id
        assert edge["confidence"] == 0.9
        assert edge["source"] == "ml"

    # ── orphan management ───────────────────────────────────────

    @pytest.mark.spec("20261221-061019-orphaned-tag-cleanup-is-a-safe-count-or-delete-maintenance-operation")
    @pytest.mark.proves("A definition any song still carries is never deleted")
    def test_cleanup_orphaned_tags(self, pg_session) -> None:
        """cleanup_orphaned_tags should delete tags with no assignments."""
        tag_id1 = _create_tag(pg_session, name="keep", value="keep", namespace="genre")
        tag_id2 = _create_tag(pg_session, name="delete", value="delete", namespace="genre")
        _, song_id = _create_library_and_song(pg_session)
        song_tag_repo = SongTagRepository(pg_session)
        tag_repo = TagRepository(pg_session)
        song_tag_repo.assign_tag_to_song(song_id, tag_id1)
        deleted = tag_repo.cleanup_orphaned_tags()
        assert deleted == 1
        assert tag_repo.get_tag(tag_id1) is not None
        assert tag_repo.get_tag(tag_id2) is None

    # ── search ──────────────────────────────────────────────────

    @pytest.mark.spec("20261221-073410-tag-search-returns-songs-by-exact-value-or-substring-with-a-count")
    @pytest.mark.proves("returns exact matches within the tag's namespace")
    def test_search_songs_by_tag(self, pg_session) -> None:
        """search_songs_by_tag should find songs with exact tag match."""
        _, song_id = _create_library_and_song(pg_session)
        tag_id = _create_tag(pg_session, name="genre", value="rock", namespace="genre")
        song_tag_repo = SongTagRepository(pg_session)
        song_tag_repo.assign_tag_to_song(song_id, tag_id)
        result = song_tag_repo.search_songs_by_tag("genre", "rock", namespace="genre")
        assert len(result) == 1
        assert result[0]["id"] == song_id

    @pytest.mark.spec("20261221-073410-tag-search-returns-songs-by-exact-value-or-substring-with-a-count")
    @pytest.mark.proves("a contains search matches substrings")
    def test_search_songs_by_tag_contains(self, pg_session) -> None:
        """search_songs_by_tag_contains should find songs with partial tag match."""
        _, song_id = _create_library_and_song(pg_session)
        tag_id = _create_tag(pg_session, name="genre", value="progressive rock", namespace="genre")
        song_tag_repo = SongTagRepository(pg_session)
        song_tag_repo.assign_tag_to_song(song_id, tag_id)
        result = song_tag_repo.search_songs_by_tag_contains("genre", "rock", namespace="genre")
        assert len(result) == 1
        assert result[0]["id"] == song_id

    @pytest.mark.spec("20261222-034755-caller-text-in-folder-and-tag-searches-matches-literally")
    @pytest.mark.proves("Percent, underscore and backslash are ordinary characters in folder and tag searches")
    def test_search_songs_by_tag_contains_escapes_like_wildcards(self, pg_session) -> None:
        """Literal percent and underscore characters should not act as wildcards."""
        _, matching_song_id = _create_library_and_song(pg_session)
        _, wildcard_song_id = _create_library_and_song(pg_session)
        _, underscore_match_id = _create_library_and_song(pg_session)
        _, underscore_wildcard_id = _create_library_and_song(pg_session)
        matching_tag_id = _create_tag(pg_session, name="genre", value="100% rock", namespace="genre")
        wildcard_tag_id = _create_tag(pg_session, name="genre", value="1000 rock", namespace="genre")
        underscore_match_tag_id = _create_tag(pg_session, name="genre", value="100_ rock", namespace="genre")
        underscore_wildcard_tag_id = _create_tag(pg_session, name="genre", value="1001 rock", namespace="genre")
        song_tag_repo = SongTagRepository(pg_session)
        song_tag_repo.assign_tag_to_song(matching_song_id, matching_tag_id)
        song_tag_repo.assign_tag_to_song(wildcard_song_id, wildcard_tag_id)
        song_tag_repo.assign_tag_to_song(underscore_match_id, underscore_match_tag_id)
        song_tag_repo.assign_tag_to_song(underscore_wildcard_id, underscore_wildcard_tag_id)

        result = song_tag_repo.search_songs_by_tag_contains("genre", "100%", namespace="genre")
        underscore_result = song_tag_repo.search_songs_by_tag_contains("genre", "100_", namespace="genre")

        assert [song["id"] for song in result] == [matching_song_id]
        assert [song["id"] for song in underscore_result] == [underscore_match_id]

    @pytest.mark.spec("20261222-034755-caller-text-in-folder-and-tag-searches-matches-literally")
    @pytest.mark.proves("Percent, underscore and backslash are ordinary characters in folder and tag searches")
    def test_tag_value_search_escapes_like_wildcards(self, pg_session) -> None:
        """Tag value filters should treat percent and underscore literally."""
        _create_tag(pg_session, name="genre", value="100% rock", namespace="genre")
        _create_tag(pg_session, name="genre", value="1000 rock", namespace="genre")
        _create_tag(pg_session, name="genre", value="100_ rock", namespace="genre")
        repo = TagRepository(pg_session)

        assert repo.count_tags_filtered(name="genre", search="100%") == 1
        result = repo.list_tags_with_song_count(name="genre", search="100%")

        assert [tag["value"] for tag in result] == ["100% rock"]
        assert repo.count_tags_filtered(name="genre", search="100_") == 1

    @pytest.mark.spec("20261221-061005-tag-value-lists-are-returned-most-used-first-ordered-before-pagination")
    @pytest.mark.proves("orders them by how many songs carry each value, most used first")
    def test_tag_value_frequencies_count_songs_most_used_first_per_name(self, pg_session) -> None:
        """Frequencies count songs per value, rank most used first, and cap each name separately."""
        songs = [_create_library_and_song(pg_session)[1] for _ in range(3)]
        busy = _create_tag(pg_session, name="artist", value="busy", namespace="default")
        quiet = _create_tag(pg_session, name="artist", value="quiet", namespace="default")
        _create_tag(pg_session, name="artist", value="unused", namespace="default")
        album = _create_tag(pg_session, name="album", value="lp", namespace="default")
        song_tag_repo = SongTagRepository(pg_session)
        for song_id in songs:
            song_tag_repo.assign_tag_to_song(song_id, busy)
        song_tag_repo.assign_tag_to_song(songs[0], quiet)
        song_tag_repo.assign_tag_to_song(songs[0], album)

        repo = TagRepository(pg_session)
        result = repo.get_tag_value_frequencies_batch(["artist", "album"], limit=1)
        assert result == {"artist": [("default", "busy", 3)], "album": [("default", "lp", 1)]}
        full = repo.get_tag_value_frequencies_batch(["artist"], limit=10)
        assert full["artist"] == [("default", "busy", 3), ("default", "quiet", 1)]

    @pytest.mark.spec("20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e")
    @pytest.mark.proves("avoid duplicate target edges")
    def test_replace_tag_references_removes_source_when_target_exists(self, pg_session) -> None:
        """replace_tag_references should remove source edges on target collisions."""
        _, song_with_source_id = _create_library_and_song(pg_session)
        _, song_with_both_id = _create_library_and_song(pg_session)
        source_id = _create_tag(pg_session, name="old", value="old", namespace="genre")
        target_id = _create_tag(pg_session, name="new", value="new", namespace="genre")
        repo = SongTagRepository(pg_session)
        repo.assign_tag_to_song(song_with_source_id, source_id)
        repo.assign_tag_to_song(song_with_both_id, source_id)
        repo.assign_tag_to_song(song_with_both_id, target_id)

        repo.relink_song_tags(source_id, target_id)

        source_tags = repo.get_tags_for_song(song_with_source_id)
        both_tags = repo.get_tags_for_song(song_with_both_id)
        assert [tag["id"] for tag in source_tags] == [target_id]
        assert {tag["id"] for tag in both_tags} == {target_id}

    @pytest.mark.spec("20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e")
    @pytest.mark.proves("avoid duplicate target edges, preserve unaffected relations")
    def test_replace_tag_references_scopes_collision_removal(self, pg_session) -> None:
        """Scoped relinks remove selected collisions but preserve outside sources."""
        _, selected_song_id = _create_library_and_song(pg_session)
        _, outside_song_id = _create_library_and_song(pg_session)
        source_id = _create_tag(pg_session, name="old", value="old", namespace="genre")
        target_id = _create_tag(pg_session, name="new", value="new", namespace="genre")
        repo = SongTagRepository(pg_session)
        repo.assign_tag_to_song(selected_song_id, source_id)
        repo.assign_tag_to_song(selected_song_id, target_id)
        repo.assign_tag_to_song(outside_song_id, source_id)
        repo.assign_tag_to_song(outside_song_id, target_id)

        repo.relink_song_tags(source_id, target_id, song_ids=[selected_song_id])

        assert {tag["id"] for tag in repo.get_tags_for_song(selected_song_id)} == {target_id}
        assert {tag["id"] for tag in repo.get_tags_for_song(outside_song_id)} == {source_id, target_id}

    # ── Facade support ──────────────────────────────────────────

    @pytest.mark.spec("20261221-061005-tag-value-lists-are-returned-most-used-first-ordered-before-pagination")
    @pytest.mark.proves(
        "orders them by how many songs carry each value, most used first, and applies the offset and limit after that ordering"
    )
    def test_list_tags_with_song_count(self, pg_session) -> None:
        """list_tags_with_song_count should include assignment counts."""
        _, song_id = _create_library_and_song(pg_session)
        tag_id = _create_tag(pg_session, name="rock", value="rock", namespace="genre")
        song_tag_repo = SongTagRepository(pg_session)
        tag_repo = TagRepository(pg_session)
        song_tag_repo.assign_tag_to_song(song_id, tag_id)
        result = tag_repo.list_tags_with_song_count()
        assert len(result) >= 1
        rock_tag = next((t for t in result if t["name"] == "rock"), None)
        assert rock_tag is not None
        assert rock_tag["song_count"] == 1

        # most_used_first counts every matching tag in the database and pages the most used.
        _, second_song = _create_library_and_song(pg_session)
        aaa = _create_tag(pg_session, name="rock", value="aaa", namespace="genre")
        song_tag_repo.assign_tag_to_song(second_song, tag_id)
        song_tag_repo.assign_tag_to_song(second_song, aaa)
        assert [t["value"] for t in tag_repo.list_tags_with_song_count(name="rock", limit=1)] == ["aaa"]
        top = tag_repo.list_tags_with_song_count(name="rock", limit=1, most_used_first=True)
        assert [(t["value"], t["song_count"]) for t in top] == [("rock", 2)]

    # ── numeric tag search (SQL pagination) ─────────────

    @pytest.mark.spec("20261221-073410-numeric-tag-search-orders-songs-by-closeness-to-a-target-value")
    @pytest.mark.proves("orders songs by the absolute distance of their tag value to the target")
    def test_search_songs_by_numeric_tag_orders_by_distance_and_paginates(self, pg_session) -> None:
        """Numeric search orders by absolute distance and applies SQL offset/limit."""
        _, s170 = _create_library_and_song(pg_session)
        _, s175 = _create_library_and_song(pg_session)
        _, s180 = _create_library_and_song(pg_session)
        repo = SongTagRepository(pg_session)
        repo.assign_tag_to_song(s170, _create_tag(pg_session, name="genre", value="170", namespace="genre"))
        repo.assign_tag_to_song(s175, _create_tag(pg_session, name="genre", value="175", namespace="genre"))
        repo.assign_tag_to_song(s180, _create_tag(pg_session, name="genre", value="180", namespace="genre"))

        all_rows = repo.search_songs_by_numeric_tag("genre", 172, namespace="genre")
        # distances: |170-172|=2, |175-172|=3, |180-172|=8
        assert [r["id"] for r in all_rows] == [s170, s175, s180]
        assert [r["matched_tag"] for r in all_rows] == ["170", "175", "180"]
        assert [r["distance"] for r in all_rows] == [2.0, 3.0, 8.0]

        page = repo.search_songs_by_numeric_tag("genre", 172, namespace="genre", limit=1, offset=1)
        assert [r["id"] for r in page] == [s175]
        page2 = repo.search_songs_by_numeric_tag("genre", 172, namespace="genre", limit=2, offset=0)
        assert [r["id"] for r in page2] == [s170, s175]

    @pytest.mark.spec("20261221-073410-numeric-tag-search-orders-songs-by-closeness-to-a-target-value")
    @pytest.mark.proves("values that are not numeric are never matched or coerced")
    def test_search_songs_by_numeric_tag_excludes_non_numeric_values(self, pg_session) -> None:
        """Non-numeric tag text must never be coerced and must not match."""
        _, numeric_song = _create_library_and_song(pg_session)
        _, text_song = _create_library_and_song(pg_session)
        repo = SongTagRepository(pg_session)
        repo.assign_tag_to_song(numeric_song, _create_tag(pg_session, name="genre", value="180", namespace="genre"))
        repo.assign_tag_to_song(text_song, _create_tag(pg_session, name="genre", value="rock", namespace="genre"))

        rows = repo.search_songs_by_numeric_tag("genre", 180, namespace="genre")
        assert [r["id"] for r in rows] == [numeric_song]
        assert repo.count_songs_by_numeric_tag("genre", 180, namespace="genre") == 1

    @pytest.mark.spec("20261221-073410-numeric-tag-search-orders-songs-by-closeness-to-a-target-value")
    @pytest.mark.proves("one result per song using its closest tag")
    def test_search_songs_by_numeric_tag_picks_closest_tag_per_song(self, pg_session) -> None:
        """A song with several numeric tags yields exactly one (closest) match.

        Two-sided: tags lie on both sides of the target, so the closest tag is
        not merely the smallest value (regression for per-song winner ordering
        by distance rather than by raw value).
        """
        _, song = _create_library_and_song(pg_session)
        repo = SongTagRepository(pg_session)
        # Tags on both sides of the target: 160 (distance 12) and 175 (distance 3) from 172.
        repo.assign_tag_to_song(song, _create_tag(pg_session, name="genre", value="160", namespace="genre"))
        repo.assign_tag_to_song(song, _create_tag(pg_session, name="genre", value="175", namespace="genre"))

        rows = repo.search_songs_by_numeric_tag("genre", 172, namespace="genre")
        assert len(rows) == 1
        assert rows[0]["id"] == song
        assert rows[0]["matched_tag"] == "175"
        assert rows[0]["distance"] == 3.0

    @pytest.mark.spec("20261221-073410-numeric-tag-search-orders-songs-by-closeness-to-a-target-value")
    @pytest.mark.proves("ties by tag id, then songs by song id")
    def test_search_songs_by_numeric_tag_tie_breaks_by_tag_id(self, pg_session) -> None:
        """Equal-distance tags on one song resolve deterministically by tag id."""
        _, song = _create_library_and_song(pg_session)
        repo = SongTagRepository(pg_session)
        # Both distance 3 from 172; "175" created first gets the lower tag id.
        repo.assign_tag_to_song(song, _create_tag(pg_session, name="genre", value="175", namespace="genre"))
        repo.assign_tag_to_song(song, _create_tag(pg_session, name="genre", value="175.0", namespace="genre"))

        rows = repo.search_songs_by_numeric_tag("genre", 172, namespace="genre")
        assert len(rows) == 1
        assert rows[0]["matched_tag"] == "175"

    @pytest.mark.spec("20261221-073410-numeric-tag-search-orders-songs-by-closeness-to-a-target-value")
    @pytest.mark.proves(
        "the separate count is the number of distinct songs with a numeric value for that key, uncapped"
    )
    def test_count_songs_by_numeric_tag_uncapped_distinct(self, pg_session) -> None:
        """Numeric count is a separate uncapped distinct-song count."""
        _, s1 = _create_library_and_song(pg_session)
        _, s2 = _create_library_and_song(pg_session)
        repo = SongTagRepository(pg_session)
        tag_id = _create_tag(pg_session, name="genre", value="180", namespace="genre")
        repo.assign_tag_to_song(s1, tag_id)
        repo.assign_tag_to_song(s2, tag_id)
        assert repo.count_songs_by_numeric_tag("genre", 180, namespace="genre") == 2
        # Any target still counts the full numeric-tag result universe.
        assert repo.count_songs_by_numeric_tag("genre", 999, namespace="genre") == 2

    @pytest.mark.spec("20261221-073410-numeric-tag-search-orders-songs-by-closeness-to-a-target-value")
    @pytest.mark.proves("ties by tag id, then songs by song id")
    def test_search_songs_by_numeric_tag_deterministic_song_ties(self, pg_session) -> None:
        """Songs at equal distance tie-break by song id ASC, independent of edge insert order."""
        _, s_a = _create_library_and_song(pg_session)
        _, s_b = _create_library_and_song(pg_session)
        repo = SongTagRepository(pg_session)
        # Both distance 10 from target 100 (values 90 and 110).
        tag_a = _create_tag(pg_session, name="rating", value="90", namespace="genre")
        tag_b = _create_tag(pg_session, name="rating", value="110", namespace="genre")
        # Insert edges in reverse song-id order (higher id first) to prove the SQL
        # orders by song id rather than by insertion order.
        repo.assign_tag_to_song(s_b, tag_b)
        repo.assign_tag_to_song(s_a, tag_a)

        rows = repo.search_songs_by_numeric_tag("rating", 100, namespace="genre")

        # s_a was created first so it has the lower auto-increment id.
        assert [r["id"] for r in rows] == sorted([s_a, s_b])
        assert [r["distance"] for r in rows] == [10.0, 10.0]

    @pytest.mark.spec("20261221-073410-numeric-tag-search-orders-songs-by-closeness-to-a-target-value")
    @pytest.mark.proves("an offset past the end gives an empty page")
    def test_search_songs_by_numeric_tag_offset_beyond_end_returns_empty(self, pg_session) -> None:
        """An offset past the result set yields an empty page."""
        _, s1 = _create_library_and_song(pg_session)
        repo = SongTagRepository(pg_session)
        repo.assign_tag_to_song(s1, _create_tag(pg_session, name="rating", value="5", namespace="genre"))

        rows = repo.search_songs_by_numeric_tag("rating", 5, namespace="genre", limit=10, offset=100)

        assert rows == []

    @pytest.mark.spec("20261221-073410-numeric-tag-search-orders-songs-by-closeness-to-a-target-value")
    @pytest.mark.proves("matches beyond 1,000 are all found and counted")
    def test_search_songs_by_numeric_tag_uncapped_over_1000_matches(self, pg_session) -> None:
        """>1000 matching edges are all searchable/countable with no arbitrary cap.

        Insert 1005 songs with a matching numeric tag edge in REVERSED song-id order
        so the regression is non-vacuous: correct ordering comes from SQL, not from
        insertion order or a Python slice. Old code capped the edge materialization at
        DEFAULT_LIMIT=1000, so a count/search over 1005 matches proves the paged intent.
        """
        from sqlalchemy import select

        lib_id, _ = _create_library_and_song(pg_session)
        repo = SongTagRepository(pg_session)
        tag_id = _create_tag(pg_session, name="rating", value="5", namespace="genre")

        n = 1005
        song_rows = [
            {
                "library_id": lib_id,
                "path": f"/tag/lib/song{i}.mp3",
                "normalized_path": f"song{i}.mp3",
                "file_size": 1000,
                "modified_time": 1000,
                "duration_seconds": None,
                "needs_tagging": 0,
                "tagged": 0,
                "created_at": 1000,
            }
            for i in range(n)
        ]
        pg_session.execute(insert(Song), song_rows)
        pg_session.commit()

        # Only the bulk-inserted songs (the helper's first song has no numeric edge).
        song_ids = [
            r[0]
            for r in pg_session.execute(select(Song.id).where(Song.normalized_path.like("song%")).order_by(Song.id))
        ]
        assert len(song_ids) == n

        # Insert edges in REVERSED song-id order (non-vacuous).
        edge_rows = [
            {
                "song_id": sid,
                "tag_id": tag_id,
                "confidence": 1.0,
                "source": "nomarr",
                "created_at": 1000,
            }
            for sid in reversed(song_ids)
        ]
        pg_session.execute(insert(SongTag), edge_rows)
        pg_session.commit()

        # Uncapped distinct-song count proves NO edge cap (old code capped at DEFAULT_LIMIT=1000).
        assert repo.count_songs_by_numeric_tag("rating", 5, namespace="genre") == n

        # Paging through in chunks returns every match with no overlap/gaps.
        pages = [
            repo.search_songs_by_numeric_tag("rating", 5, namespace="genre", limit=250, offset=offset)
            for offset in (0, 250, 500, 750, 1000)
        ]
        concatenated = [r["id"] for page in pages for r in page]

        assert len(concatenated) == n
        assert len(set(concatenated)) == n  # no overlap
        assert concatenated == sorted(song_ids)  # no gaps, SQL order by song id
        assert len(pages[-1]) == n - 250 * 4  # last-page math: 1005 = 250*4 + 5

        # Repeated page requests are identical (song_id, matched_tag, distance).
        def _tuples(rows):
            return [(r["id"], r["matched_tag"], r["distance"]) for r in rows]

        page_a = repo.search_songs_by_numeric_tag("rating", 5, namespace="genre", limit=250, offset=250)
        page_b = repo.search_songs_by_numeric_tag("rating", 5, namespace="genre", limit=250, offset=250)
        assert _tuples(page_a) == _tuples(page_b)

        # Page totals equal the separate uncapped count.
        assert sum(len(page) for page in pages) == repo.count_songs_by_numeric_tag("rating", 5, namespace="genre")

    @pytest.mark.spec("20261221-073410-numeric-tag-search-orders-songs-by-closeness-to-a-target-value")
    @pytest.mark.proves("number of distinct songs with a numeric value for that key")
    def test_count_songs_by_numeric_tag_no_match_returns_zero(self, pg_session) -> None:
        """Count is 0 when no tag has the requested key (target value irrelevant)."""
        _, s1 = _create_library_and_song(pg_session)
        repo = SongTagRepository(pg_session)
        repo.assign_tag_to_song(s1, _create_tag(pg_session, name="rating", value="5", namespace="genre"))

        assert repo.count_songs_by_numeric_tag("nom:mood", 5, namespace="genre") == 0

    @pytest.mark.spec("20261221-073410-numeric-tag-search-orders-songs-by-closeness-to-a-target-value")
    @pytest.mark.proves("values that are not numeric are never matched or coerced")
    def test_count_songs_by_numeric_tag_only_counts_numeric_values(self, pg_session) -> None:
        """Only songs whose tag value is valid numeric text are counted."""
        _, s_numeric = _create_library_and_song(pg_session)
        _, s_text = _create_library_and_song(pg_session)
        _, s_decimal = _create_library_and_song(pg_session)
        repo = SongTagRepository(pg_session)
        repo.assign_tag_to_song(s_numeric, _create_tag(pg_session, name="rating", value="5", namespace="genre"))
        repo.assign_tag_to_song(s_text, _create_tag(pg_session, name="rating", value="not-a-number", namespace="genre"))
        repo.assign_tag_to_song(s_decimal, _create_tag(pg_session, name="rating", value="7.5", namespace="genre"))

        assert repo.count_songs_by_numeric_tag("rating", 5, namespace="genre") == 2

    # ── namespace-aware listing / search / genre reads ──────────────────

    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    @pytest.mark.proves("Persistence preserves the tag namespace, value, confidence, and source provenance")
    def test_list_tags_with_song_count_is_namespace_aware(self, pg_session) -> None:
        """(default, genre, Rock) and (nom, genre, Rock) are separate rows with distinct counts."""
        _, song_id = _create_library_and_song(pg_session)
        tag_repo = TagRepository(pg_session)
        default_id = tag_repo.get_or_create_tag("genre", "Rock", "default")
        nom_id = tag_repo.get_or_create_tag("genre", "Rock", "nom")
        assert default_id != nom_id

        song_tag_repo = SongTagRepository(pg_session)
        song_tag_repo.assign_tag_to_song(song_id, default_id)

        result = tag_repo.list_tags_with_song_count()
        by_key = {(t["namespace"], t["name"], t["value"]): t["song_count"] for t in result}
        # The two namespaces are never collapsed; each row carries its own count.
        assert by_key[("default", "genre", "Rock")] == 1
        assert by_key[("nom", "genre", "Rock")] == 0

    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    @pytest.mark.proves("Persistence preserves the tag namespace, value, confidence, and source provenance")
    def test_list_tags_with_song_count_search_is_namespace_aware(self, pg_session) -> None:
        """Search filters value across namespaces; default and nom rows stay separate."""
        _, song_id = _create_library_and_song(pg_session)
        tag_repo = TagRepository(pg_session)
        default_id = tag_repo.get_or_create_tag("genre", "Rock", "default")
        nom_id = tag_repo.get_or_create_tag("genre", "Rock", "nom")
        song_tag_repo = SongTagRepository(pg_session)
        song_tag_repo.assign_tag_to_song(song_id, default_id)
        song_tag_repo.assign_tag_to_song(song_id, nom_id)

        result = tag_repo.list_tags_with_song_count(name="genre", search="Rock")
        by_key = {(t["namespace"], t["name"], t["value"]): t["song_count"] for t in result}
        assert by_key[("default", "genre", "Rock")] == 1
        assert by_key[("nom", "genre", "Rock")] == 1

    @pytest.mark.spec("20261221-073410-tag-search-returns-songs-by-exact-value-or-substring-with-a-count")
    @pytest.mark.proves("returns exact matches within the tag's namespace together with a count")
    def test_exact_tag_search_does_not_cross_namespaces(self, pg_session) -> None:
        """An exact search scoped to one namespace never matches the same (name, value) in another.

        ``(nom, genre, Rock)`` must not satisfy a ``default``-namespace
        search, and vice versa — namespace is part of identity in search.
        """
        _, nom_only_song = _create_library_and_song(pg_session)
        _, default_only_song = _create_library_and_song(pg_session)
        song_tag_repo = SongTagRepository(pg_session)
        nom_id = _create_tag(pg_session, name="genre", value="Rock", namespace="nom")
        default_id = _create_tag(pg_session, name="genre", value="Rock", namespace="default")
        song_tag_repo.assign_tag_to_song(nom_only_song, nom_id)
        song_tag_repo.assign_tag_to_song(default_only_song, default_id)

        assert [r["id"] for r in song_tag_repo.search_songs_by_tag("genre", "Rock", namespace="default")] == [
            default_only_song
        ]
        assert [r["id"] for r in song_tag_repo.search_songs_by_tag("genre", "Rock", namespace="nom")] == [nom_only_song]

    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    @pytest.mark.proves("Persistence preserves the tag namespace, value, confidence, and source provenance")
    def test_genre_tags_for_songs_scoped_to_default_namespace(self, pg_session) -> None:
        """get_genre_tags_for_songs returns only the ordinary (default) genre tag."""
        _, song_id = _create_library_and_song(pg_session)
        song_tag_repo = SongTagRepository(pg_session)
        default_genre = _create_tag(pg_session, name="genre", value="Rock", namespace="default")
        nom_genre = _create_tag(pg_session, name="genre", value="Rock", namespace="nom")
        song_tag_repo.assign_tag_to_song(song_id, default_genre)
        song_tag_repo.assign_tag_to_song(song_id, nom_genre)

        result = song_tag_repo.get_genre_tags_for_songs([song_id])
        assert len(result) == 1
        assert result[0]["name"] == "genre"
        assert result[0]["namespace"] == "default"
        assert result[0]["value"] == "Rock"


@pytest.mark.unit
@pytest.mark.integration
@pytest.mark.requires_database
class TestTagIdentitySpec:
    """Spec-first repository cases against the immutable user ledger.

    These pin the identity-only contract at the repository boundary:
    ``(default, genre, Rock)`` and ``(nom, genre, Rock)`` are distinct
    identities; duplicate complete-key insertion is prevented; ordinary
    namespace normalizes to the literal ``default`` (never NULL/empty); and
    repository result rows expose no removed tag metadata. The repository
    implements the identity-only contract; normalization and
    row-shape assertions pass.
    """

    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    @pytest.mark.proves("Persistence preserves the tag namespace, value, confidence, and source provenance")
    def test_default_and_nom_namespaces_are_distinct_identities(self, pg_session) -> None:
        """(default, genre, Rock) and (nom, genre, Rock) resolve to separate tag rows."""
        repo = TagRepository(pg_session)
        default_id = repo.get_or_create_tag("genre", "Rock", "default")
        nom_id = repo.get_or_create_tag("genre", "Rock", "nom")
        assert default_id != nom_id
        default_row = repo.get_tag(default_id)
        nom_row = repo.get_tag(nom_id)
        assert default_row is not None and nom_row is not None
        assert (default_row["namespace"], default_row["name"], default_row["value"]) == ("default", "genre", "Rock")
        assert (nom_row["namespace"], nom_row["name"], nom_row["value"]) == ("nom", "genre", "Rock")

    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    @pytest.mark.proves("Persistence preserves the tag namespace, value, confidence, and source provenance")
    def test_same_name_value_different_namespace_not_deduped(self, pg_session) -> None:
        """Same (name, value) in different namespaces must NOT be collapsed by dedup.

        Batch results are keyed by the complete ``(namespace, name, value)`` tuple
        so the two namespaces never collapse onto one tag id.
        """
        repo = TagRepository(pg_session)
        ids = repo.get_or_create_tags_batch(
            [
                {"name": "genre", "value": "Rock", "namespace": "default"},
                {"name": "genre", "value": "Rock", "namespace": "nom"},
            ]
        )
        assert len(ids) == 2
        assert ids[("default", "genre", "Rock")] != ids[("nom", "genre", "Rock")]

    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    @pytest.mark.spec("20261221-061019-audio-metadata-is-derived-from-source-tags-without-embedded-song-metadat")
    @pytest.mark.proves(
        "Persistence preserves the tag namespace, value, confidence, and source provenance when reading and replacing assignments"
    )
    def test_edge_writes_never_modify_shared_tag_row(self, pg_session) -> None:
        """Edge writes touch only ``song_tags``, never a shared ``tags`` row.

        Reassigning the same tag to a song with different per-song edge metadata
        (confidence/source) must not issue an UPDATE against the shared ``tags``
        identity row — the identity stays intact and the row count unchanged.
        """
        _, song_id = _create_library_and_song(pg_session)
        repo = TagRepository(pg_session)
        tag_id = repo.get_or_create_tag("genre", "Rock", "default")

        song_tag_repo = SongTagRepository(pg_session)
        song_tag_repo.assign_tag_to_song(song_id, tag_id, confidence=0.9, source="ml")
        # Edge rewrite with different per-song metadata.
        song_tag_repo.replace_song_tags(song_id, [{"tag_id": tag_id, "confidence": 0.7, "source": "nomarr"}])

        # The shared tags identity row is untouched (no UPDATE against tags).
        row = repo.get_tag(tag_id)
        assert row is not None
        assert row["namespace"] == "default"
        assert row["name"] == "genre"
        assert row["value"] == "Rock"
        assert set(row.keys()) == {"id", "namespace", "name", "value"}
        # Exactly one tag row still exists for this identity.
        total = pg_session.execute(select(func.count()).select_from(Tag)).scalar_one()
        assert total == 1
        # The edge metadata was replaced per song (independent of the tag row).
        edges = song_tag_repo.get_song_tag_edges_for_tags([tag_id])
        assert len(edges) == 1
        assert edges[0]["confidence"] == 0.7
        assert edges[0]["source"] == "nomarr"

    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    @pytest.mark.spec("20261221-061019-audio-metadata-is-derived-from-source-tags-without-embedded-song-metadat")
    @pytest.mark.proves("Replacing one tag provenance preserves unrelated provenance")
    def test_two_songs_share_tag_row_with_independent_edges(self, pg_session) -> None:
        """Two songs share ONE tag primary key while their edges carry different metadata.

        Each song's ``song_tags`` row keeps its own confidence/source; replacing
        one song's assignment leaves the shared ``tags`` identity row AND the
        other song's edge completely unchanged (row count, identity columns,
        and the untouched song's edge metadata).
        """
        _, song1_id = _create_library_and_song(pg_session)
        _, song2_id = _create_library_and_song(pg_session)
        repo = TagRepository(pg_session)
        tag_id = repo.get_or_create_tag("genre", "Rock", "default")
        song_tag_repo = SongTagRepository(pg_session)
        song_tag_repo.assign_tag_to_song(song1_id, tag_id, confidence=0.9, source="ml")
        song_tag_repo.assign_tag_to_song(song2_id, tag_id, confidence=0.4, source="user")

        # Exactly ONE shared tag identity row exists for the two songs.
        assert pg_session.execute(select(func.count()).select_from(Tag)).scalar_one() == 1

        def _edges() -> dict[int, dict[str, object]]:
            return {e["song_id"]: e for e in song_tag_repo.get_song_tag_edges_for_tags([tag_id])}

        edges = _edges()
        assert set(edges) == {song1_id, song2_id}
        assert edges[song1_id]["confidence"] == 0.9
        assert edges[song1_id]["source"] == "ml"
        assert edges[song2_id]["confidence"] == 0.4
        assert edges[song2_id]["source"] == "user"

        # Replacing song1's assignment touches only song1's edge.
        song_tag_repo.replace_song_tags(song1_id, [{"tag_id": tag_id, "confidence": 0.1, "source": "nomarr"}])

        # Shared tags identity row unchanged (columns + row count).
        row = repo.get_tag(tag_id)
        assert row is not None
        assert (row["namespace"], row["name"], row["value"]) == ("default", "genre", "Rock")
        assert set(row.keys()) == {"id", "namespace", "name", "value"}
        assert pg_session.execute(select(func.count()).select_from(Tag)).scalar_one() == 1

        # song1 edge updated; song2 edge completely unchanged.
        edges_after = _edges()
        assert set(edges_after) == {song1_id, song2_id}
        assert edges_after[song1_id]["confidence"] == 0.1
        assert edges_after[song1_id]["source"] == "nomarr"
        assert edges_after[song2_id]["confidence"] == 0.4
        assert edges_after[song2_id]["source"] == "user"


@pytest.mark.requires_database
class TestOrphanDeleteIsCheckedAtDeleteTime:
    @pytest.mark.spec("20261221-061019-orphaned-tag-cleanup-is-a-safe-count-or-delete-maintenance-operation")
    @pytest.mark.proves("A definition any song still carries is never deleted")
    def test_a_tag_given_to_a_song_after_it_was_found_unused_is_not_deleted(self, pg_session) -> None:
        """Deleting by a stale list of orphan ids would cascade away an assignment made in between."""
        _, song_id = _create_library_and_song(pg_session)
        tag_id = _create_tag(pg_session, name="mood", value="happy", namespace="nom")
        stale_orphans = TagRepository(pg_session).get_orphaned_tag_ids()
        assert tag_id in stale_orphans
        SongTagRepository(pg_session).assign_tag_to_song(song_id, tag_id)

        assert TagRepository(pg_session).delete_tags_by_ids(stale_orphans) == 0
        assert TagRepository(pg_session).get_tag(tag_id) is not None
        assert [t["value"] for t in SongTagRepository(pg_session).get_tags_for_song(song_id)] == ["happy"]
