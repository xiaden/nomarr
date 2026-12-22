"""Tests for nomarr.components.tagging.tag_query_comp module.

Asserts the locator-keyed domain-facing API. All reads route
through the sealed ``LibraryTagsDb`` facade using ``TagRef`` /
``SongIdentity`` and typed results (``SongTagAssignment`` / ``Song`` /
``TagUsage``); bare ``Song`` results are projected to UUID-bearing
``SongIdentity`` locators via the public carrier projection
(``locators_for_carriers``). No generated id, row, resolver, or path heuristic
participates in the analytics helpers.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.components.tagging.tag_query_comp import (
    _matches_tag_operator,
    assignments_to_tags,
    get_file_ids_for_mood_tags,
    get_file_ids_for_tags,
    get_tag_songs_with_metadata,
    list_songs_for_tag,
    list_tags_by_name,
)
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_dataclass import Song
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment, TagRef, TagUsage
from nomarr.helpers.song_locator_codec import encode_song_locator

# Canonical lowercase version-4 UUID accepted by the opaque ``nom1`` codec.
_LIBRARY_UUID = "6313b0d3-d270-4a8e-9e0d-21e8255107e3"
_LIBRARY = Library(name="Music", root_path="/music", library_uuid=_LIBRARY_UUID)
_LIBRARY_IDENTITY = LibraryIdentity(library_uuid=_LIBRARY_UUID, name="Music", root_path="/music")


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
    """Build the ``SongIdentity`` a resolved song projects to."""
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
    """Wire the public carrier projection facades for the given library/song pairs."""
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


class TestMatchesTagOperator:
    """Tests for _matches_tag_operator."""

    @pytest.mark.spec("20261222-023509-tag-comparison-operators-are-evaluated-in-application-code-over-a-fixed-")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_true_for_equal_values(self) -> None:
        assert _matches_tag_operator("rock", "==", "rock") is True
        assert _matches_tag_operator("rock", "==", "jazz") is False

    @pytest.mark.spec("20261222-023509-tag-comparison-operators-are-evaluated-in-application-code-over-a-fixed-")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_true_for_different_values_with_not_equal(self) -> None:
        assert _matches_tag_operator("rock", "!=", "jazz") is True
        assert _matches_tag_operator("rock", "!=", "rock") is False

    @pytest.mark.spec("20261222-023509-tag-comparison-operators-are-evaluated-in-application-code-over-a-fixed-")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_contains_is_case_insensitive(self) -> None:
        assert _matches_tag_operator("Dream Pop", "CONTAINS", "dream") is True
        assert _matches_tag_operator("Dream Pop", "CONTAINS", "metal") is False

    @pytest.mark.spec("20261222-023509-tag-comparison-operators-are-evaluated-in-application-code-over-a-fixed-")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_notcontains_returns_true_when_value_is_absent(self) -> None:
        assert _matches_tag_operator("Dream Pop", "NOTCONTAINS", "metal") is True
        assert _matches_tag_operator("Dream Pop", "NOTCONTAINS", "dream") is False

    @pytest.mark.spec("20261222-023509-tag-comparison-operators-are-evaluated-in-application-code-over-a-fixed-")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_greater_than_compares_numerically_when_possible(self) -> None:
        assert _matches_tag_operator("10", ">", 2) is True
        assert _matches_tag_operator("2", ">", 10) is False

    @pytest.mark.spec("20261222-023509-tag-comparison-operators-are-evaluated-in-application-code-over-a-fixed-")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_less_than_compares_numerically_when_possible(self) -> None:
        assert _matches_tag_operator("2", "<", 10) is True
        assert _matches_tag_operator("10", "<", 2) is False

    @pytest.mark.spec("20261222-023509-tag-comparison-operators-are-evaluated-in-application-code-over-a-fixed-")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_falls_back_to_string_comparison_for_non_numeric_values(self) -> None:
        assert _matches_tag_operator("beta", ">", "alpha") is True
        assert _matches_tag_operator("alpha", "<", "beta") is True


class TestAssignmentsToTags:
    """Tests for the public ``assignments_to_tags`` projection."""

    @pytest.mark.spec("20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_merges_duplicate_names_and_preserves_order(self) -> None:
        assignments = [
            SongTagAssignment(name="genre", value="Rock"),
            SongTagAssignment(name="genre", value="Pop"),
            SongTagAssignment(name="artist", value="A"),
        ]

        tags = assignments_to_tags(assignments)

        assert tags.to_dict() == {"artist": ("A",), "genre": ("Rock", "Pop")}

    @pytest.mark.spec("20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_empty_input_raises_canonical_value_error(self) -> None:
        with pytest.raises(ValueError):
            assignments_to_tags([])


class TestListTagsByName:
    """Tests for list_tags_by_name."""

    @pytest.mark.spec("20261221-061005-tag-value-lists-are-returned-most-used-first-ordered-before-pagination")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_sorts_by_song_count_using_aggregate_lookup(self) -> None:
        # The database sorts and pages (a 38,000-value tag sorted in Python took ~1 s).
        mock_db = MagicMock()
        mock_db.library.list_tags_with_song_count.return_value = (
            TagUsage(identity=TagRef(name="genre", value="Jazz"), song_count=3),
            TagUsage(identity=TagRef(name="genre", value="Rock"), song_count=1),
        )

        result = list_tags_by_name(mock_db, name="genre", limit=10, offset=0, sort_by_count=True)

        assert result == [
            {"id": "Jazz", "name": "genre", "value": "Jazz", "namespace": "default", "song_count": 3},
            {"id": "Rock", "name": "genre", "value": "Rock", "namespace": "default", "song_count": 1},
        ]
        mock_db.library.list_tags_with_song_count.assert_called_once_with(
            name="genre", search=None, limit=10, offset=0, most_used_first=True
        )


class TestListSongsForTag:
    """Tests for list_songs_for_tag."""

    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_song_locators_from_domain_songs(self) -> None:
        mock_db = MagicMock()
        electronic = TagRef(name="genre", value="Electronic")
        song = _song(normalized_path="a.mp3")
        mock_db.library.find_songs_with_tag.return_value = (song,)
        _wire_projection(mock_db, [(_LIBRARY, [song])])

        result = list_songs_for_tag(mock_db, electronic, limit=5, offset=2)

        assert result == [_locator("a.mp3")]
        mock_db.library.find_songs_with_tag.assert_called_once_with(electronic, limit=5, offset=2)


class TestGetTagSongsWithMetadata:
    """Tests for get_tag_songs_with_metadata."""

    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_tag_song_items_with_opaque_locator_file_id(self) -> None:
        mock_db = MagicMock()
        electronic = TagRef(name="genre", value="Electronic")
        song = _song()
        mock_db.library.find_songs_with_tag.return_value = (song,)
        _wire_projection(mock_db, [(_LIBRARY, [song])])
        mock_db.library.get_song.return_value = song
        mock_db.library.list_tags_for_song.return_value = (
            SongTagAssignment(name="title", value="Neon"),
            SongTagAssignment(name="artist", value="Synthwave Artist"),
            SongTagAssignment(name="album", value="Retro"),
        )

        result = get_tag_songs_with_metadata(mock_db, electronic, limit=5, offset=2)

        assert len(result) == 1
        assert result[0]["file_id"] == encode_song_locator(_locator("song.mp3"))
        assert result[0]["file_id"].startswith("nom1")
        assert result[0]["title"] == "Neon"
        assert result[0]["artist"] == "Synthwave Artist"
        assert result[0]["album"] == "Retro"
        assert result[0]["path"] == "/music/song.mp3"
        mock_db.library.find_songs_with_tag.assert_called_once_with(electronic, limit=5, offset=2)
        mock_db.library.get_song.assert_called_once_with(_locator("song.mp3"))
        mock_db.library.list_tags_for_song.assert_called_once_with(_locator("song.mp3"))


class TestGetFileIdsForTags:
    """Tests for get_file_ids_for_tags (locator-keyed, library-scoped by uuid)."""

    @pytest.mark.spec("20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_scopes_locators_to_library_uuid(self) -> None:
        """Library scope filters projected locators on the owning library uuid."""
        mock_db = MagicMock()
        other_library = Library(name="Other", root_path="/other", library_uuid="aaaaaaaa-1111-4bbb-8ccc-222222222222")
        in_library = _song(normalized_path="a.mp3")
        out_of_library = _song(normalized_path="z.mp3")
        mock_db.library.list_tags.return_value = (TagRef(name="genre", value="Rock"),)
        mock_db.library.find_songs_with_tag.return_value = (in_library, out_of_library)
        _wire_projection(mock_db, [(_LIBRARY, [in_library]), (other_library, [out_of_library])])

        result = get_file_ids_for_tags(mock_db, [("genre", "Rock")], library=_LIBRARY)

        assert result == {("genre", "Rock"): {_locator("a.mp3")}}


class TestGetFileIdsForMoodTags:
    """Tests for get_file_ids_for_mood_tags (locator-keyed, CONTAINS matching)."""

    @pytest.mark.spec("20261221-061019-tag-analytics-computes-bounded-arbitrary-tag-co-occurrence-matrices")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_uses_contains_matching_for_mood_tags(self) -> None:
        """Mood tags are stored as arrays, so we need CONTAINS matching."""
        mock_db = MagicMock()
        first = _song(normalized_path="a.mp3")
        second = _song(normalized_path="b.mp3")
        third = _song(normalized_path="c.mp3")
        mock_db.library.find_songs_with_tag_contains.side_effect = [
            (first, second),
            (second, third),
        ]
        _wire_projection(mock_db, [(_LIBRARY, [first, second, third])])

        result = get_file_ids_for_mood_tags(
            mock_db,
            mood_values=["aggressive", "happy"],
            mood_tier="mood-strict",
        )

        assert result == {
            "aggressive": {_locator("a.mp3"), _locator("b.mp3")},
            "happy": {_locator("b.mp3"), _locator("c.mp3")},
        }
        # Verify CONTAINS method was called (not exact match) with domain identities
        assert mock_db.library.find_songs_with_tag_contains.call_count == 2
        mock_db.library.find_songs_with_tag_contains.assert_any_call(
            TagRef(name="nom:mood-strict", value="aggressive", namespace="nom"),
            limit=None,
        )
        mock_db.library.find_songs_with_tag_contains.assert_any_call(
            TagRef(name="nom:mood-strict", value="happy", namespace="nom"),
            limit=None,
        )

    @pytest.mark.spec("20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_scopes_to_library_when_provided(self) -> None:
        """A library should restrict results to locators owned by that library."""
        other_library = Library(name="Other", root_path="/other", library_uuid="aaaaaaaa-1111-4bbb-8ccc-222222222222")
        mock_db = MagicMock()
        in_library = _song(normalized_path="a.mp3")
        out_of_library = _song(normalized_path="z.mp3")
        mock_db.library.find_songs_with_tag_contains.return_value = (in_library, out_of_library)
        _wire_projection(mock_db, [(_LIBRARY, [in_library]), (other_library, [out_of_library])])

        result = get_file_ids_for_mood_tags(
            mock_db,
            mood_values=["aggressive"],
            mood_tier="mood-strict",
            library=_LIBRARY,
        )

        assert result == {"aggressive": {_locator("a.mp3")}}

    @pytest.mark.spec("20261221-061019-tag-analytics-computes-bounded-arbitrary-tag-co-occurrence-matrices")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_handles_empty_results(self) -> None:
        """Empty results should return empty sets."""
        mock_db = MagicMock()
        mock_db.library.find_songs_with_tag_contains.return_value = ()

        result = get_file_ids_for_mood_tags(
            mock_db,
            mood_values=["nonexistent"],
            mood_tier="mood-strict",
        )

        assert result == {"nonexistent": set()}
