"""Tag co-occurrence is counted in one SQL statement.

One query replaces a query per tag value with sets intersected in Python, which took up to 34 s on a large
library.
"""

from __future__ import annotations

import pytest

from nomarr.components.tagging.tag_query_comp import count_tag_co_occurrence
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


@pytest.mark.spec("20261221-061019-tag-analytics-computes-bounded-arbitrary-tag-co-occurrence-matrices")
@pytest.mark.spec("20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv")
def test_matrix_counts_songs_carrying_both_tags(db, seed_data) -> None:
    song1, song2, song3 = seed_data["song_identities"][:3]
    # song1: happy (strict) + rock; song2: sad; song3 (other library): rock + "happy, upbeat".
    db.library.replace_song_tags(
        song3,
        [
            SongTagAssignment(name="nom:genre", value="rock", namespace="nom", source="ml"),
            SongTagAssignment(name="nom:mood-strict", value="happy, upbeat", namespace="nom", source="ml"),
        ],
    )
    x = [("nom:mood-strict", "happy"), ("nom:mood-strict", "sad")]
    y = [("nom:genre", "rock"), ("nom:genre", "*"), ("nom:genre", "jazz")]

    # Spec: matrix[j][i] is the songs with both; a mood matches a value containing it; "*" is any value.
    assert count_tag_co_occurrence(db, x, y) == [[2, 0], [2, 0], [0, 0]]

    # Spec: library scope counts only that library's songs.
    lib1 = next(lib for lib in db.library.list_libraries() if lib.library_uuid == song1.library.library_uuid)
    assert count_tag_co_occurrence(db, x, y, lib1) == [[1, 0], [1, 0], [0, 0]]
    assert song2.library == song1.library

    # Spec: empty axes give an empty matrix.
    assert count_tag_co_occurrence(db, [], y) == [[], [], []]
    assert count_tag_co_occurrence(db, x, []) == []
