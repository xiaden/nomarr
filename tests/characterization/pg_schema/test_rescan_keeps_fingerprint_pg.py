"""A rescan of a modified file keeps the song's fingerprint and first-seen time.

A rescan that writes every payload column on conflict, including ``chromaprint=None`` and a new
``created_at``, erases the fingerprint that move detection and external-change checks compare
against at every tag edit made outside Nomarr.
"""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import (
    ChromaprintValue,
    LibraryIdentity,
    SongIdentity,
    SongScanUpdate,
    SongUpsertInput,
)
from nomarr.persistence.models.song import Song

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]

_NAME = "rescan-fingerprint"


def _remove_own(db) -> None:
    for lib in db.library.list_libraries():
        if lib.name == _NAME:
            db.library.remove_library(lib)


def _scanned(library: LibraryIdentity, *, file_size: int, modified_time: int) -> SongUpsertInput:
    return SongUpsertInput(
        library=library,
        path=f"{library.root_path}/a.flac",
        scan=SongScanUpdate(
            normalized_path="a.flac", file_size=file_size, modified_time=modified_time, duration_seconds=1.0
        ),
    )


@pytest.fixture
def library(db):
    _remove_own(db)
    lib = db.library.create_library(Library(name=_NAME, root_path="/music/rescan-fingerprint"))
    yield LibraryIdentity(library_uuid=lib.library_uuid or "", name=lib.name, root_path=lib.root_path)
    _remove_own(db)


@pytest.mark.spec("20261221-061020-rescanning-a-library-never-resets-the-processing-state-of-songs-it-alrea")
@pytest.mark.proves("an existing song keeps its stored audio fingerprint and the time Nomarr first saw it")
def test_rescanning_a_modified_file_keeps_its_fingerprint_and_first_seen_time(db, pg_engine, library) -> None:
    db.library.add_songs_to_library_batch([_scanned(library, file_size=1, modified_time=1)])
    db.library.set_chromaprint(SongIdentity(library, "a.flac"), ChromaprintValue(value="AQAAfp", provenance="test"))
    with Session(pg_engine) as session:
        created_before = session.scalar(select(Song.created_at).where(Song.path == f"{library.root_path}/a.flac"))

    db.library.add_songs_to_library_batch([_scanned(library, file_size=999, modified_time=888)])

    with Session(pg_engine) as session:
        row = session.execute(
            select(Song.chromaprint, Song.created_at, Song.file_size, Song.modified_time).where(
                Song.path == f"{library.root_path}/a.flac"
            )
        ).one()
    assert row.chromaprint == "AQAAfp"
    assert row.created_at == created_before
    assert (row.file_size, row.modified_time) == (999, 888)
