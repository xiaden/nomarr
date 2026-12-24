"""Tag co-occurrence is counted in one SQL statement.

One query replaces a query per tag value with sets intersected in Python, which took up to 34 s on a large
library.
"""

from __future__ import annotations

import pytest

from nomarr.components.tagging.tag_query_comp import count_tag_co_occurrence
from nomarr.helpers.dataclasses.song_tag_dataclass import CalibrationMoodMarker, MoodAssignments, SongTagAssignment

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


@pytest.mark.spec("20261221-061019-tag-analytics-computes-bounded-arbitrary-tag-co-occurrence-matrices")
@pytest.mark.spec("20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv")
@pytest.mark.proves("A tag value matches the whole value exactly: 'happy' does not count songs tagged 'not happy'.")
def test_matrix_counts_songs_carrying_both_tags(db, seed_data) -> None:
    song1, song2, song3 = seed_data["song_identities"][:3]
    # song1: happy (strict) + rock; song2: sad; song3 (other library): rock + happy + "not happy".
    db.library.replace_song_tags(
        song3,
        [
            SongTagAssignment(name="nom:genre", value="rock", namespace="nom", source="ml"),
        ],
    )
    db.library.tags.replace_mood_tags(
        song3, MoodAssignments(strict=("happy",), loose=("not happy",)), CalibrationMoodMarker.uncalibrated()
    )
    x = [("nom:mood-strict", "happy"), ("nom:mood-strict", "sad")]
    y = [("nom:genre", "rock"), ("nom:genre", "*"), ("nom:genre", "jazz")]

    # Spec: matrix[j][i] is the songs with both; a value matches exactly; "*" is any value.
    assert count_tag_co_occurrence(db, x, y) == [[2, 0], [2, 0], [0, 0]]

    # Spec: "happy" does not count a song tagged "not happy".
    assert count_tag_co_occurrence(db, [("nom:mood-loose", "happy"), ("nom:mood-loose", "not happy")], y[:1]) == [
        [0, 1]
    ]

    # Spec: library scope counts only that library's songs.
    lib1 = next(lib for lib in db.library.list_libraries() if lib.library_uuid == song1.library.library_uuid)
    assert count_tag_co_occurrence(db, x, y, lib1) == [[1, 0], [1, 0], [0, 0]]
    assert song2.library == song1.library

    # Spec: empty axes give an empty matrix.
    assert count_tag_co_occurrence(db, [], y) == [[], [], []]
    assert count_tag_co_occurrence(db, x, []) == []
