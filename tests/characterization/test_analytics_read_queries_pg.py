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

from nomarr.components.analytics.mood_analysis_comp import get_mood_correlations
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity
from nomarr.helpers.dataclasses.song_tag_dataclass import (
    MoodAssignments,
    TagRef,
)

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.library_dataclass import Library


pytestmark = [pytest.mark.characterization, pytest.mark.requires_database]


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
    @pytest.mark.spec("20261224-131634-mood-and-tag-charts-count-songs-not-tags")
    @pytest.mark.proves("The charts can be limited to one library, and then count only its songs.")
    def test_library_scope_counts_only_that_librarys_songs(self, db, seed_data) -> None:
        # Spec: with a library, only its songs' assignments are returned; song_count counts those songs.
        lib1, lib2 = _libraries(seed_data)
        for song, mood in zip(seed_data["song_identities"], ("happy", "calm", "happy"), strict=True):
            db.library.tags.replace_mood_tags(song, MoodAssignments(regular=(mood,)), "0" * 32)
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

    @pytest.mark.spec("20261224-131634-mood-and-tag-charts-count-songs-not-tags")
    @pytest.mark.proves("The charts can be limited to one library, and then count only its songs.")
    def test_mood_pairs_of_a_library_leave_out_other_libraries(self, db, seed_data) -> None:
        lib1, lib2 = _libraries(seed_data)
        moods = (("happy",), ("happy", "calm"), ("happy", "calm"))
        for song, carried in zip(seed_data["song_identities"], moods, strict=True):
            db.library.tags.replace_mood_tags(song, MoodAssignments(regular=carried), "0" * 32)

        assert get_mood_correlations(db, "nom").mood_correlations["happy"]["calm"] == pytest.approx(0.667)
        assert get_mood_correlations(db, "nom", lib1).mood_correlations["happy"]["calm"] == 0.5
        assert get_mood_correlations(db, "nom", lib2).mood_correlations["happy"]["calm"] == 1.0


class TestSongTotals:
    @pytest.mark.spec("20261224-131634-mood-and-tag-charts-count-songs-not-tags")
    @pytest.mark.proves("The charts can be limited to one library, and then count only its songs.")
    def test_all_libraries_and_each_library(self, db, seed_data) -> None:
        # Spec: (songs, total duration seconds, total bytes) for everything, or for one library.
        lib1, lib2 = _libraries(seed_data)

        assert db.library.song_totals() == (3, pytest.approx(720.5), 3584000)
        assert db.library.song_totals(lib1) == (2, pytest.approx(420.5), 1536000)
        assert db.library.song_totals(lib2) == (1, pytest.approx(300.0), 2048000)
