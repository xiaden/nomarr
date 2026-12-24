"""A song's tags read back in the order they were written.

Without ORDER BY on the read, the search results' tag lists come back in a different order run to
run.
"""

from __future__ import annotations

import pytest
from sqlalchemy import text

from nomarr.helpers.dataclasses.song_tag_dataclass import CalibrationMoodMarker, SongTagAssignment

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]

# Deliberately not in name or value order, so only write order can produce it.
_WRITTEN = [
    ("genre", "Rock", "default"),
    ("genre", "Blues", "default"),
    ("artist", "Zed", "default"),
    ("nom:source", "Happy", "nom"),
    ("genre", "Ambient", "default"),
    ("nom:source", "Fringe", "nom"),
]


def _assignments(order: list[tuple[str, str, str]]) -> list[SongTagAssignment]:
    return [SongTagAssignment(name=n, value=v, namespace=ns, source="test") for n, v, ns in order]


def _move_first_rows_to_heap_end(pg_engine, db, song, rows: int) -> None:
    """Rewrite a song's first-written edges so the table stores them last: unordered reads then differ."""
    song_id = db._vector_repo._resolve_song_storage_id(song)
    with pg_engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE song_tags SET confidence = confidence WHERE id IN "
                "(SELECT id FROM song_tags WHERE song_id = :song ORDER BY id LIMIT :rows)"
            ),
            {"song": song_id, "rows": rows},
        )


@pytest.fixture(autouse=True)
def no_seeded_moods(db, seed_data) -> None:
    """The seed's moods stay through a tag replace; without them a read returns exactly what the test wrote."""
    for song in seed_data["song_identities"]:
        db.library.tags.replace_mood_tags(song, None, CalibrationMoodMarker.uncalibrated())


@pytest.mark.spec("20261222-034755-song-listings-and-tag-searches-return-every-match-from-the-library-asked")
@pytest.mark.proves("A song's own tags read back in the order they were written.")
def test_single_and_batch_reads_keep_write_order(db, seed_data, pg_engine) -> None:
    # Spec: list_tags_for_song and list_song_tags_for_songs return each song's tags in the
    # order they were written, so a file's genres keep their order and pages are stable,
    # even when the table stores the rows in another order.
    first, second = seed_data["song_identities"][:2]
    db.library.replace_song_tags(first, _assignments(_WRITTEN))
    db.library.replace_song_tags(second, _assignments(list(reversed(_WRITTEN))))
    _move_first_rows_to_heap_end(pg_engine, db, first, 2)
    _move_first_rows_to_heap_end(pg_engine, db, second, 2)

    def read(tags: tuple[SongTagAssignment, ...]) -> list[tuple[str, str, str]]:
        return [(t.name, str(t.value), t.namespace) for t in tags]

    assert read(db.library.list_tags_for_song(first)) == _WRITTEN
    batch = db.library.list_song_tags_for_songs([second, first])
    assert read(batch[first]) == _WRITTEN
    assert read(batch[second]) == list(reversed(_WRITTEN))


@pytest.mark.spec("20261222-034755-song-listings-and-tag-searches-return-every-match-from-the-library-asked")
@pytest.mark.proves("A song's own tags read back in the order they were written.")
def test_rewrite_takes_the_new_order(db, seed_data) -> None:
    # Spec: replacing a song's tags replaces their order too (the read follows the latest write).
    song = seed_data["song_identities"][0]
    db.library.replace_song_tags(song, _assignments(_WRITTEN))
    rewritten = _WRITTEN[3:] + _WRITTEN[:3]
    db.library.replace_song_tags(song, _assignments(rewritten))
    assert [(t.name, str(t.value), t.namespace) for t in db.library.list_tags_for_song(song)] == rewritten
