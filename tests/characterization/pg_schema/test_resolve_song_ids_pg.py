"""Resolving many songs' ids is indexed: per library, ``normalized_path IN (...)`` in chunks.

One ``library_id = ? AND normalized_path = ?`` OR branch per song cannot be answered from
uq_songs_library_norm_path, and ran into Postgres' statement timeout on a 46,000-song library. This
proves the lookup returns the right mapping (two libraries sharing a path, duplicates, unknown
paths, more paths than one chunk) and resolves a library-sized batch well inside the timeout.
"""

from __future__ import annotations

import time

import pytest

from nomarr.helpers.constants.db_batches import SONG_RESOLVE_BATCH
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import (
    LibraryIdentity,
    SongIdentity,
    SongScanUpdate,
    SongUpsertInput,
)

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]

BIG = 12_000  # more than two chunks of SONG_RESOLVE_BATCH


def _remove_own(db) -> None:
    """Remove only this module's libraries (never anyone else's)."""
    for lib in db.library.list_libraries():
        if lib.name in {"big", "small"}:
            db.library.remove_library(lib)


def _identity(lib: Library) -> LibraryIdentity:
    return LibraryIdentity(library_uuid=lib.library_uuid or "", name=lib.name, root_path=lib.root_path)


@pytest.fixture
def libraries(db):
    _remove_own(db)
    big = _identity(db.library.create_library(Library(name="big", root_path="/music/big")))
    small = _identity(db.library.create_library(Library(name="small", root_path="/music/small")))
    for library, count in ((big, BIG), (small, 3)):
        for start in range(0, count, 2000):
            db.library.add_songs_to_library_batch(
                [
                    SongUpsertInput(
                        library=library,
                        path=f"{library.root_path}/{i:05d}.flac",
                        scan=SongScanUpdate(
                            normalized_path=f"{i:05d}.flac", file_size=1, modified_time=1, duration_seconds=1.0
                        ),
                    )
                    for i in range(start, min(start + 2000, count))
                ]
            )
    yield big, small
    _remove_own(db)


@pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
@pytest.mark.proves("encoding its library's UUID and its normalized library-relative path")
def test_resolves_across_libraries_chunks_duplicates_and_unknown_paths(db, libraries) -> None:
    assert SONG_RESOLVE_BATCH < BIG // 2
    big, small = libraries
    wanted = [SongIdentity(big, f"{i:05d}.flac") for i in range(BIG)]
    wanted += [SongIdentity(small, "00001.flac"), SongIdentity(big, "00001.flac")]  # same path, both libraries
    wanted += [SongIdentity(big, "missing.flac"), SongIdentity(small, "09999.flac")]  # unknown in that library

    found = db.library.list_songs_by_identity(wanted)

    # Song.path is absolute, so it names the library too.
    got = [s.path for s in found]
    expected = [f"/music/big/{i:05d}.flac" for i in range(BIG)] + ["/music/small/00001.flac", "/music/big/00001.flac"]
    assert got == expected


@pytest.mark.spec("20261221-102010-song-locators-are-resolved-per-library-in-chunks-of-5-000-against-the-un")
@pytest.mark.proves("so a library-sized resolve stays inside the statement time limit")
def test_a_library_sized_batch_resolves_quickly(db, libraries) -> None:
    big, _small = libraries
    wanted = [SongIdentity(big, f"{i:05d}.flac") for i in range(BIG)]
    times = []
    for _ in range(3):  # the best of three, so another program on the machine does not fail it
        started = time.perf_counter()
        found = db.library.list_songs_by_identity(wanted)
        times.append(time.perf_counter() - started)
        assert len(found) == BIG
    # One OR branch per song took 1.8 s here on an idle machine; per-library IN lists take 0.12 s.
    assert min(times) < 1.2, f"resolving {BIG} songs took {min(times):.1f}s"
