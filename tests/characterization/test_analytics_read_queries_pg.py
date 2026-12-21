"""Real-database tests for the aggregate reads behind the analytics pages.

Analytics pages load in under a second. Each read below replaces a loop that fetched every tag, song or row
into Python; the specs are the answers those loops gave, now computed by one query. Runs against the migrated
pgvector container.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

import numpy as np
import pytest

from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment, TagRef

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
    def test_columns_are_ordered_by_name_value_id_and_each_assignment_is_one_entry(self, db, seed_data) -> None:
        # Spec: tags are the columns, ordered by name, value, id; one entry per (song, tag) assignment.
        _tag_all(
            db,
            seed_data,
            [
                [_tag("nom:mood-strict", "happy"), _tag("nom:mood-strict", "calm")],
                [_tag("nom:mood-strict", "happy"), _tag("nom:mood-loose", "happy")],
                [_tag("nom:mood-strict", "calm")],
            ],
        )

        incidence = db.library.tag_incidence(("nom:mood-strict", "nom:mood-loose"))

        loose_happy = TagRef("nom:mood-loose", "happy", "nom")
        strict_calm = TagRef("nom:mood-strict", "calm", "nom")
        strict_happy = TagRef("nom:mood-strict", "happy", "nom")
        keys = [(tag.name, str(tag.value)) for tag in incidence.tags]
        assert keys == sorted(keys)
        assert {loose_happy, strict_calm, strict_happy} <= set(incidence.tags)
        assert incidence.song_count == 3
        assert len(incidence.song_index) == len(incidence.tag_index) == 5
        assert incidence.song_index.dtype == incidence.tag_index.dtype == np.int32
        assert _tags_per_song(incidence) == sorted(
            [
                frozenset({strict_happy, strict_calm}),
                frozenset({strict_happy, loose_happy}),
                frozenset({strict_calm}),
            ],
            key=lambda tags: sorted(map(repr, tags)),
        )

    def test_only_named_tags_in_any_namespace_are_included(self, db, seed_data) -> None:
        # Spec: tags are selected by name alone, whatever their namespace; other names never appear.
        _tag_all(
            db,
            seed_data,
            [
                [_tag("nom:mood-regular", "happy"), _tag("genre", "Rock", "default")],
                [_tag("nom:mood-regular", "happy", "other")],
                [],
            ],
        )

        incidence = db.library.tag_incidence(("nom:mood-regular",))

        assert {tag.name for tag in incidence.tags} == {"nom:mood-regular"}
        assert {tag.namespace for tag in incidence.tags} == {"nom", "other"}
        assert incidence.song_count == 2

    def test_library_scope_counts_only_that_librarys_songs(self, db, seed_data) -> None:
        # Spec: with a library, only its songs' assignments are returned; song_count counts those songs.
        lib1, lib2 = _libraries(seed_data)
        _tag_all(
            db,
            seed_data,
            [
                [_tag("nom:mood-regular", "happy")],
                [_tag("nom:mood-regular", "calm")],
                [_tag("nom:mood-regular", "happy")],
            ],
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

    def test_no_matching_tags_gives_an_empty_incidence(self, db, seed_data) -> None:
        incidence = db.library.tag_incidence(("nom:no-such-tag",))

        assert incidence.tags == ()
        assert incidence.song_count == 0
        assert incidence.matrix().shape == (0, 0)


class TestTopTagsBySongCount:
    def test_ties_at_the_cut_are_all_returned(self, db, seed_data) -> None:
        # Spec: the top *limit* tags by song count plus every tag tied with the last one, so a
        # caller's own sort-and-cut picks exactly what it would from all tags.
        _tag_all(
            db,
            seed_data,
            [
                [_tag("nom:mood-regular", "a"), _tag("nom:mood-regular", "b"), _tag("nom:mood-regular", "c")],
                [_tag("nom:mood-regular", "a"), _tag("nom:mood-regular", "b"), _tag("nom:mood-regular", "c")],
                [_tag("nom:mood-regular", "a"), _tag("nom:mood-regular", "d")],
            ],
        )

        def counts(limit: int) -> dict[str, int]:
            usages = db.library.top_tags_by_song_count(limit=limit, name="nom:mood-regular")
            return {str(usage.identity.value): usage.song_count for usage in usages}

        assert counts(1) == {"a": 3}
        assert counts(2) == {"a": 3, "b": 2, "c": 2}  # b and c tie for the last place
        assert counts(3) == {"a": 3, "b": 2, "c": 2}
        assert counts(4) == {"a": 3, "b": 2, "c": 2, "d": 1}

    def test_namespace_and_name_filters(self, db, seed_data) -> None:
        # Spec: namespace, exclude_namespace and name each restrict which tags compete for the top places.
        _tag_all(
            db,
            seed_data,
            [
                [_tag("nom:mood-strict", "happy"), _tag("genre", "Rock", "default")],
                [_tag("nom:mood-strict", "happy"), _tag("genre", "Rock", "default")],
                [_tag("nom:energy_tier", "high"), _tag("genre", "Jazz", "default")],
            ],
        )

        def found(**filters: str) -> dict[tuple[str, str, str], int]:
            usages = db.library.top_tags_by_song_count(limit=10, **filters)
            return {(u.identity.namespace, u.identity.name, str(u.identity.value)): u.song_count for u in usages}

        assert found(namespace="nom") == {("nom", "nom:mood-strict", "happy"): 2, ("nom", "nom:energy_tier", "high"): 1}
        assert found(exclude_namespace="nom") == {("default", "genre", "Rock"): 2, ("default", "genre", "Jazz"): 1}
        assert found(name="genre", namespace="default") == {
            ("default", "genre", "Rock"): 2,
            ("default", "genre", "Jazz"): 1,
        }
        assert found(name="nom:energy_tier") == {("nom", "nom:energy_tier", "high"): 1}

    def test_tags_nobody_carries_are_not_returned(self, db, seed_data) -> None:
        # Spec: only assigned tags have a song count (at least 1); the seed's unassigned tags never appear.
        _tag_all(db, seed_data, [[], [], []])

        assert db.library.top_tags_by_song_count(limit=10) == ()


class TestSongTotals:
    def test_all_libraries_and_each_library(self, db, seed_data) -> None:
        # Spec: (songs, total duration seconds, total bytes) for everything, or for one library.
        lib1, lib2 = _libraries(seed_data)

        assert db.library.song_totals() == (3, pytest.approx(720.5), 3584000)
        assert db.library.song_totals(lib1) == (2, pytest.approx(420.5), 1536000)
        assert db.library.song_totals(lib2) == (1, pytest.approx(300.0), 2048000)

    def test_a_library_without_songs_totals_zero(self, db, seed_data) -> None:
        empty = db.library.create_library(Library(name="EmptyLib", root_path="/tmp/empty"))

        assert db.library.song_totals(empty) == (0, 0.0, 0)


class TestCountDistinctValuesInLibrary:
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

    def test_unknown_library_counts_zero(self, db, seed_data) -> None:
        _tag_all(db, seed_data, [[_tag("artist", "A", "default")], [], []])

        unknown = LibraryIdentity(library_uuid=str(uuid.uuid4()))
        assert db.library.count_distinct_values_in_library("artist", unknown) == 0


class TestNamespaceFilters:
    def test_list_tags_with_song_count_namespace_filter(self, db, seed_data) -> None:
        # Spec: list_tags_with_song_count(namespace=) lists only that namespace's tags, with their song counts.
        _tag_all(
            db,
            seed_data,
            [
                [_tag("genre", "Rock", "default"), _tag("genre", "rock", "nom")],
                [_tag("genre", "Rock", "default")],
                [],
            ],
        )

        def counts(**filters: str) -> dict[tuple[str, str], int]:
            usages = db.library.list_tags_with_song_count(name="genre", limit=10, **filters)
            return {(u.identity.namespace, str(u.identity.value)): u.song_count for u in usages}

        assert counts(namespace="nom") == {("nom", "rock"): 1}
        assert counts(namespace="default") == {("default", "Rock"): 2}
        assert counts() == {("nom", "rock"): 1, ("default", "Rock"): 2}

    def test_list_tag_values_by_song_namespace_filter(self, db, seed_data) -> None:
        # Spec: list_tag_values_by_song reads the ``default`` namespace unless another one is named.
        lib1, _ = _libraries(seed_data)
        _tag_all(
            db,
            seed_data,
            [
                [_tag("genre", "Rock", "default"), _tag("genre", "rock", "nom")],
                [],
                [],
            ],
        )
        song = SongIdentity(library=_identity(lib1), normalized_path="song1.flac")

        assert db.library.list_tag_values_by_song(["genre"]) == {song: {"genre": ("Rock",)}}
        assert db.library.list_tag_values_by_song(["genre"], namespace="nom") == {song: {"genre": ("rock",)}}
