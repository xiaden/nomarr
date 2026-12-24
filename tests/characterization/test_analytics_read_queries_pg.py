"""Real-database tests for the aggregate reads behind the analytics pages.

Analytics pages load in under a second. Each read below replaces a loop that fetched every tag, song
or row into Python; the specs are the answers those loops gave, now computed by one query. Runs
against the migrated pgvector container.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

import numpy as np
import pytest

from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity
from nomarr.helpers.dataclasses.song_tag_dataclass import (
    CalibrationMoodMarker,
    MoodAssignments,
    SongTagAssignment,
    TagRef,
)

if TYPE_CHECKING:
    from nomarr.persistence.db import Database

pytestmark = [pytest.mark.characterization, pytest.mark.requires_database]


def _tag(name: str, value: str, namespace: str = "nom") -> SongTagAssignment:
    return SongTagAssignment(name=name, value=value, namespace=namespace)


def _tag_all(db: Database, seed_data: dict[str, Any], per_song: list[list[SongTagAssignment]]) -> None:
    """Replace every seeded song's tags (song1, song2 in TestLib1; song3 in TestLib2)."""
    for song, assignments in zip(seed_data["songs"], per_song, strict=True):
        db.library.replace_song_tags(song, assignments)


def _libraries(seed_data: dict[str, Any]) -> tuple[Library, Library]:
    lib1, lib2 = seed_data["libraries"]
    return lib1, lib2


def _identity(library: Library) -> LibraryIdentity:
    return LibraryIdentity(library_uuid=library.library_uuid or "")


def _tags_per_song(incidence: Any) -> list[frozenset[TagRef]]:
    """The set of tags each counted song carries, in a fixed order (song numbering is arbitrary)."""
    grid = incidence.matrix()
    carried = [frozenset(incidence.tags[j] for j in np.flatnonzero(row)) for row in grid]
    return sorted(carried, key=lambda tags: sorted(map(repr, tags)))


class TestTagIncidence:
    @pytest.mark.spec("20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv")
    def test_library_scope_counts_only_that_librarys_songs(self, db, seed_data) -> None:
        # Spec: with a library, only its songs' assignments are returned; song_count counts those songs.
        lib1, lib2 = _libraries(seed_data)
        for song, mood in zip(seed_data["song_identities"], ("happy", "calm", "happy"), strict=True):
            db.library.tags.replace_mood_tags(
                song, MoodAssignments(regular=(mood,)), CalibrationMoodMarker.uncalibrated()
            )
        happy = TagRef("nom:mood-regular", "happy", "nom")
        calm = TagRef("nom:mood-regular", "calm", "nom")

        first = db.library.tag_incidence(("nom:mood-regular",), library=_identity(lib1))
        second = db.library.tag_incidence(("nom:mood-regular",), library=_identity(lib2))
        unknown = db.library.tag_incidence(
            ("nom:mood-regular",), library=LibraryIdentity(library_uuid=str(uuid.uuid4()))
        )

        assert first.song_count == 2
        assert _tags_per_song(first) == sorted([frozenset({happy}), frozenset({calm})], key=lambda t: repr(t))
        assert second.song_count == 1
        assert _tags_per_song(second) == [frozenset({happy})]
        assert unknown.song_count == 0
        assert len(unknown.song_index) == 0

    @pytest.mark.spec("20261221-061019-tag-analytics-computes-bounded-arbitrary-tag-co-occurrence-matrices")
    def test_no_matching_tags_gives_an_empty_incidence(self, db, seed_data) -> None:
        incidence = db.library.tag_incidence(("nom:no-such-tag",))

        assert incidence.tags == ()
        assert incidence.song_count == 0
        assert incidence.matrix().shape == (0, 0)


class TestSongTotals:
    @pytest.mark.spec("20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv")
    def test_all_libraries_and_each_library(self, db, seed_data) -> None:
        # Spec: (songs, total duration seconds, total bytes) for everything, or for one library.
        lib1, lib2 = _libraries(seed_data)

        assert db.library.song_totals() == (3, pytest.approx(720.5), 3584000)
        assert db.library.song_totals(lib1) == (2, pytest.approx(420.5), 1536000)
        assert db.library.song_totals(lib2) == (1, pytest.approx(300.0), 2048000)

    @pytest.mark.spec("20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv")
    def test_a_library_without_songs_totals_zero(self, db, seed_data) -> None:
        empty = db.library.create_library(Library(name="EmptyLib", root_path="/tmp/empty"))

        assert db.library.song_totals(empty) == (0, 0.0, 0)


class TestCountDistinctValuesInLibrary:
    @pytest.mark.spec("20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv")
    def test_counts_distinct_values_among_the_librarys_songs(self, db, seed_data) -> None:
        # Spec: artists/albums of one library = distinct values of that tag name on its songs, in any namespace.
        lib1, lib2 = _libraries(seed_data)
        _tag_all(
            db,
            seed_data,
            [
                [_tag("artist", "A", "default"), _tag("album", "X", "default")],
                [_tag("artist", "A", "other"), _tag("album", "Y", "default")],
                [_tag("artist", "B", "default"), _tag("album", "X", "default"), _tag("album", "Z", "default")],
            ],
        )

        assert db.library.count_distinct_values_in_library("artist", _identity(lib1)) == 1
        assert db.library.count_distinct_values_in_library("album", _identity(lib1)) == 2
        assert db.library.count_distinct_values_in_library("artist", _identity(lib2)) == 1
        assert db.library.count_distinct_values_in_library("album", _identity(lib2)) == 2
        assert db.library.count_distinct_values_in_library("composer", _identity(lib1)) == 0

    @pytest.mark.spec("20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv")
    def test_unknown_library_counts_zero(self, db, seed_data) -> None:
        _tag_all(db, seed_data, [[_tag("artist", "A", "default")], [], []])

        unknown = LibraryIdentity(library_uuid=str(uuid.uuid4()))
        assert db.library.count_distinct_values_in_library("artist", unknown) == 0
