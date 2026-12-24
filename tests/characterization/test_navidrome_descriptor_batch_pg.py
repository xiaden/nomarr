"""Resolving locator tokens to descriptors reads the library a fixed number of times.

Reading the owning library once per token and hydrating one descriptor per locator costs a 200-track
playlist 600+ round trips.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from sqlalchemy import event

from nomarr.facades.navidrome import NavidromeConfig, NavidromeFacade
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import (
    LibraryIdentity,
    SongIdentity,
    SongScanUpdate,
    SongUpsertInput,
)
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment
from nomarr.helpers.song_locator_codec import encode_song_locator

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]

_SONGS = 200
_UNKNOWN_LIBRARY = "00000000-0000-4000-8000-000000000000"


def _identity(library: Library) -> LibraryIdentity:
    assert library.library_uuid is not None
    return LibraryIdentity(library_uuid=library.library_uuid, name=library.name, root_path=library.root_path)


def _token(library_uuid: str, path: str) -> str:
    return encode_song_locator(SongIdentity(library=LibraryIdentity(library_uuid=library_uuid), normalized_path=path))


@pytest.fixture
def library_with_songs(db):
    """Two libraries; the first holds ``_SONGS`` tagged songs ``s0.mp3`` ... ."""
    for existing in db.library.list_libraries():
        db.library.remove_library(existing)
    first = db.library.create_library(Library(name="BatchLibA", root_path="/tmp/batch-a"))
    second = db.library.create_library(Library(name="BatchLibB", root_path="/tmp/batch-b"))
    identity = _identity(first)
    db.library.add_songs_to_library_batch(
        [
            SongUpsertInput(
                library=identity,
                path=f"/tmp/batch-a/s{i}.mp3",
                scan=SongScanUpdate(
                    normalized_path=f"s{i}.mp3", file_size=1000 + i, modified_time=1000, duration_seconds=100.0 + i
                ),
            )
            for i in range(_SONGS)
        ]
    )
    db.library.add_songs_to_library_batch(
        [
            SongUpsertInput(
                library=_identity(second),
                path="/tmp/batch-b/other.mp3",
                scan=SongScanUpdate(normalized_path="other.mp3", file_size=5, modified_time=1000, duration_seconds=9.0),
            )
        ]
    )
    for i in range(_SONGS):
        db.library.replace_song_tags(
            SongIdentity(library=identity, normalized_path=f"s{i}.mp3"),
            [
                SongTagAssignment(name="title", value=f"Song {i}", namespace="default", source="test"),
                SongTagAssignment(name="artist", value="Artist", namespace="default", source="test"),
            ],
        )
    yield first, second
    for existing in db.library.list_libraries():
        db.library.remove_library(existing)


def _service(db) -> NavidromeFacade:
    return NavidromeFacade(db=db, cfg=NavidromeConfig(namespace="nom"), config_service=MagicMock())


def _count_statements(db, run) -> int:
    seen: list[str] = []

    def record(_conn, _cursor, statement, *_args) -> None:
        seen.append(statement)

    engine = db._pg_engine
    event.listen(engine, "before_cursor_execute", record)
    try:
        run()
    finally:
        event.remove(engine, "before_cursor_execute", record)
    return len(seen)


@pytest.mark.spec("20261223-084722-resolving-many-locator-tokens-to-descriptors-issues-the-same-number-of-s")
@pytest.mark.proves("so the number of SQL statements does not grow with the number of tokens")
def test_statement_count_is_the_same_for_5_and_200_tokens(db, library_with_songs) -> None:
    first, _ = library_with_songs
    service = _service(db)
    uuid = first.library_uuid or ""
    few = [_token(uuid, f"s{i}.mp3") for i in range(5)]
    many = [_token(uuid, f"s{i}.mp3") for i in range(_SONGS)]

    results = {}
    counts = {
        "few": _count_statements(db, lambda: results.update(few=service.resolve_files_to_descriptors(few))),
        "many": _count_statements(db, lambda: results.update(many=service.resolve_files_to_descriptors(many))),
    }

    assert len(results["few"].descriptors) == 5
    assert len(results["many"].descriptors) == _SONGS
    assert counts["few"] == counts["many"]


@pytest.mark.spec("20261221-073412-resolving-locator-tokens-back-to-descriptors-skips-malformed-tokens-and-")
@pytest.mark.proves(
    "missing_songs for well-formed tokens naming no song or library, refused_songs for malformed tokens"
)
def test_mixed_tokens_resolve_and_count_as_before(db, library_with_songs) -> None:
    first, second = library_with_songs
    service = _service(db)
    uuid_a, uuid_b = first.library_uuid or "", second.library_uuid or ""
    good_a, good_b = _token(uuid_a, "s3.mp3"), _token(uuid_b, "other.mp3")
    tokens = [
        good_a,
        "not-a-token",
        _token(_UNKNOWN_LIBRARY, "s3.mp3"),
        _token(uuid_a, "gone.mp3"),
        good_a,  # duplicate
        good_b,
        _token(uuid_b, "s3.mp3"),  # known library, song lives in the other one
    ]

    result = service.resolve_files_to_descriptors(tokens)

    assert list(result.descriptors) == [good_a, good_b]
    assert result.descriptors[good_a]["title"] == "Song 3"
    assert result.descriptors[good_a]["duration_ms"] == 103000
    assert result.descriptors[good_a]["nomarr_file_key"] == good_a
    assert result.descriptors[good_b]["nomarr_file_key"] == good_b
    assert (result.missing_songs, result.refused_songs) == (3, 1)
