"""A smart-playlist rule on one tag reads the database in a fixed number of statements.

A head score is stored as text and is unique per song, so the rule "above 0.5" matches thousands of
distinct values. The matcher queried the songs of each matching value on its own (about 3 ms each,
minutes for a title or a score); it now asks for all of them at once. The songs matched must stay
exactly those of the per-value reading, which the tests below rebuild for every operator.
"""

from __future__ import annotations

import random
import uuid

import pytest
from sqlalchemy import delete, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from nomarr.components.library.library_song_query_comp import locators_for_carriers
from nomarr.components.library.song_query_types import TrackSong
from nomarr.components.tagging.tag_query_comp import _matches_tag_operator, get_file_ids_matching_tag
from nomarr.persistence.models.library import Library
from nomarr.persistence.models.song import Song
from nomarr.persistence.models.song_tag import SongTag
from nomarr.persistence.models.tag import Tag

pytestmark = [pytest.mark.integration, pytest.mark.requires_database]

_OPERATORS = ("==", "=", "!=", ">", "<", ">=", "<=", "CONTAINS", "NOTCONTAINS")
#: Queried values: numbers as text and as numbers, text, empty, mixed case, a number-like string.
_QUERY_VALUES: tuple = (0.5, "0.50", 7, "7", "abc", "ABC", "", "b", "-3", "1e1", 10)
#: Stored values: equal numbers written differently, signs, exponents, padding, text, case, empty.
_STORED = (
    "0.5",
    "0.50",
    "0.25",
    "0.75",
    "7",
    "7.0",
    " 7 ",
    "10",
    "2",
    "1e1",
    "-3",
    "abc",
    "ABC",
    "Abc",
    "b",
    "",
    "x y",
)


def _seed(engine, *, prefix: str, songs: int, values_per_name: int | None = None) -> tuple[str, str]:
    """One library of ``songs`` songs; tag ``<prefix>-a`` in two namespaces, each song with one to three values."""
    rng = random.Random(7)
    name = f"{prefix}-a"
    pool = _STORED if values_per_name is None else tuple(f"{i / values_per_name:.6f}" for i in range(values_per_name))
    library_uuid = str(uuid.uuid4())
    with Session(engine) as session:
        library = Library(
            library_uuid=library_uuid,
            name=prefix,
            path=f"/{prefix}",
            library_type="music",
            created_at=1,
            updated_at=1,
        )
        session.add(library)
        session.flush()
        tags: dict[tuple[str, str], int] = {}
        for namespace in ("default", "nom"):
            for value in pool:
                tag = Tag(namespace=namespace, name=name, value=value)
                session.add(tag)
                session.flush()
                tags[(namespace, value)] = tag.id
        other = Tag(namespace="default", name=f"{prefix}-other", value="abc")
        session.add(other)
        session.flush()
        for number in range(songs):
            song = Song(
                library_id=library.id,
                path=f"/{prefix}/{number}.flac",
                normalized_path=f"{number}.flac",
                file_size=1,
                modified_time=1,
                created_at=1,
            )
            session.add(song)
            session.flush()
            for namespace, value in {
                (rng.choice(("default", "nom")), rng.choice(pool)) for _ in range(rng.randint(1, 3))
            }:
                session.add(SongTag(song_id=song.id, tag_id=tags[(namespace, value)], source="test", created_at=1))
            if number % 5 == 0:
                session.add(SongTag(song_id=song.id, tag_id=other.id, source="test", created_at=1))
        session.commit()
    return name, library_uuid


def _drop(engine, prefix: str) -> None:
    with Session(engine) as session:
        session.execute(delete(Library).where(Library.name == prefix))
        session.execute(delete(Tag).where(Tag.name.like(f"{prefix}-%")))
        session.commit()


def _per_value_reading(db, name: str, operator: str, value) -> set:
    """What the matcher returned before: the songs of each matching tag value, queried one value at a time."""
    matching = [
        t for t in db.library.list_tags(name=name, limit=None) if _matches_tag_operator(t.value, operator, value)
    ]
    songs = [song for tag in matching for song in db.library.find_songs_with_tag(tag, limit=None)]
    carriers = [TrackSong(song=song, metadata={}, isrc=None) for song in songs]
    return {locator for locator in locators_for_carriers(db, carriers) if locator is not None}


@pytest.fixture
def statements(pg_engine):
    seen: list[str] = []

    def record(conn, cursor, statement, parameters, context, executemany) -> None:
        seen.append(statement)

    event.listen(Engine, "before_cursor_execute", record)
    yield seen
    event.remove(Engine, "before_cursor_execute", record)


@pytest.mark.spec("20261225-230726-a-comparison-with-a-number-reads-the-stored-text-as-a-number")
@pytest.mark.proves("A comparison with a number reads the stored text as a number")
def test_every_operator_matches_the_songs_of_the_per_value_reading(db, pg_engine) -> None:
    prefix = f"tqm-{uuid.uuid4().hex[:8]}"
    name, _ = _seed(pg_engine, prefix=prefix, songs=60)
    try:
        compared = 0
        for operator in _OPERATORS:
            for value in _QUERY_VALUES:
                expected = _per_value_reading(db, name, operator, value)
                assert get_file_ids_matching_tag(db, name, operator, value) == expected, (operator, value)
                compared += bool(expected)
        assert compared > 20  # the library is varied enough that most rules match something
    finally:
        _drop(pg_engine, prefix)


@pytest.mark.spec("20261225-230726-a-comparison-with-a-number-reads-the-stored-text-as-a-number")
@pytest.mark.proves("A comparison with a number reads the stored text as a number")
def test_the_number_of_statements_does_not_grow_with_the_matching_values(db, pg_engine, statements) -> None:
    counts = []
    for songs in (40, 400):
        prefix = f"tqm-{uuid.uuid4().hex[:8]}"
        name, _ = _seed(pg_engine, prefix=prefix, songs=songs, values_per_name=songs)
        try:
            statements.clear()
            found = get_file_ids_matching_tag(db, name, ">", 0.25)
            counts.append(len(statements))
            assert len(found) > songs // 3  # about three quarters of the values match
        finally:
            _drop(pg_engine, prefix)
    assert counts[0] == counts[1]
    assert counts[0] <= 10
