"""Shared fixtures and helpers for characterization tests.

Provides:
- Session-scoped PostgreSQL container via testcontainers
- Alembic migration runner against the test database
- Database instance with seed data factory
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import (
    LibraryIdentity,
    SongIdentity,
    SongScanUpdate,
    SongUpsertInput,
)
from nomarr.helpers.dataclasses.song_tag_dataclass import (
    CalibrationMoodMarker,
    MoodAssignments,
    SongTagAssignment,
    TagRef,
)
from nomarr.helpers.time_helper import now_ms

if TYPE_CHECKING:
    from nomarr.persistence.db import Database

# ---------------------------------------------------------------------------
# Session-scoped fixtures: container, migrations, ``db``, ``pg_engine`` and
# ``pg_session`` come from the root ``tests/conftest.py`` (one container per
# test session). ``inference_session`` is the name these tests use for the
# per-test rolled-back session.
# ---------------------------------------------------------------------------


@pytest.fixture()
def inference_session(pg_session):
    """Per-test transactional session on the real PostgreSQL database (see ``pg_session``)."""
    return pg_session


# ---------------------------------------------------------------------------
# Function-scoped fixtures: seed data
# ---------------------------------------------------------------------------


@pytest.fixture()
def seed_data(db):
    """Insert seed data into the test database using the sealed domain facade.

    Seed creation goes through the canonical typed domain contracts —
    ``create_library(Library)``, ``add_songs_to_library_batch(SongUpsertInput, …)``,
    ``ensure_tag(TagRef)``, ``replace_song_tags(SongIdentity, …)`` and
    ``start_scan(Library, …)``. The returned song identities are semantic
    ``SongIdentity`` locators; semantic identities are constructed
    directly (no integer-handle resolver crossing) and exposed under
    ``song_identities``.

    Creates:
    - 2 libraries
    - 3 songs (2 in library 1, 1 in library 2)
    - 5 tags
    - 1 scan record for library 1

    Returns a dict with the created domain values for use in tests.
    """
    # Clean up any existing data first (idempotent)
    _cleanup_seed_data(db)

    created: dict[str, list[object]] = {
        "libraries": [],
        "songs": [],
        "song_identities": [],
        "tags": [],
        "scans": [],
    }

    # Create 2 libraries (domain values)
    lib1 = db.library.create_library(Library(name="TestLib1", root_path="/tmp/test1"))
    lib2 = db.library.create_library(Library(name="TestLib2", root_path="/tmp/test2"))
    created["libraries"] = [lib1, lib2]

    # Create 3 songs (2 in lib1, 1 in lib2) through the canonical typed
    # SongUpsert batch owner. The returned values are locator-shaped identities;
    # generated persistence IDs remain private to the repository.
    now_ms_val = now_ms()
    song_identities = list(
        db.library.add_songs_to_library_batch(
            [
                SongUpsertInput(
                    library=LibraryIdentity(
                        library_uuid=lib1.library_uuid or "", name=lib1.name, root_path=lib1.root_path
                    ),
                    path="/tmp/test1/song1.flac",
                    scan=SongScanUpdate(
                        normalized_path="song1.flac",
                        file_size=1024000,
                        modified_time=now_ms_val.value,
                        duration_seconds=180.5,
                    ),
                ),
                SongUpsertInput(
                    library=LibraryIdentity(
                        library_uuid=lib1.library_uuid or "", name=lib1.name, root_path=lib1.root_path
                    ),
                    path="/tmp/test1/song2.mp3",
                    scan=SongScanUpdate(
                        normalized_path="song2.mp3",
                        file_size=512000,
                        modified_time=now_ms_val.value,
                        duration_seconds=240.0,
                    ),
                ),
            ]
        )
    )
    song_identities.extend(
        db.library.add_songs_to_library_batch(
            [
                SongUpsertInput(
                    library=LibraryIdentity(
                        library_uuid=lib2.library_uuid or "", name=lib2.name, root_path=lib2.root_path
                    ),
                    path="/tmp/test2/song3.flac",
                    scan=SongScanUpdate(
                        normalized_path="song3.flac",
                        file_size=2048000,
                        modified_time=now_ms_val.value,
                        duration_seconds=300.0,
                    ),
                )
            ]
        )
    )
    created["songs"] = song_identities
    created["song_identities"] = song_identities

    # Create 5 tags via the domain identity (never a storage id).
    tag1 = db.library.ensure_tag(TagRef(name="nom:mood-strict", value="happy", namespace="nom"))
    tag2 = db.library.ensure_tag(TagRef(name="nom:mood-strict", value="sad", namespace="nom"))
    tag3 = db.library.ensure_tag(TagRef(name="nom:genre", value="rock", namespace="nom"))
    tag4 = db.library.ensure_tag(TagRef(name="nom:genre", value="jazz", namespace="nom"))
    tag5 = db.library.ensure_tag(TagRef(name="nom:tempo", value="fast", namespace="nom"))
    created["tags"] = [tag1, tag2, tag3, tag4, tag5]

    # Rebuild the same semantic locators with complete library metadata for
    # tag reads; raw storage IDs never cross this fixture boundary.
    assert lib1.library_uuid is not None
    assert lib2.library_uuid is not None
    song1 = SongIdentity(
        library=LibraryIdentity(library_uuid=lib1.library_uuid, name=lib1.name, root_path=lib1.root_path),
        normalized_path="song1.flac",
    )
    song2 = SongIdentity(
        library=LibraryIdentity(library_uuid=lib1.library_uuid, name=lib1.name, root_path=lib1.root_path),
        normalized_path="song2.mp3",
    )
    song3 = SongIdentity(
        library=LibraryIdentity(library_uuid=lib2.library_uuid, name=lib2.name, root_path=lib2.root_path),
        normalized_path="song3.flac",
    )
    created["song_identities"] = [song1, song2, song3]
    created["songs"] = [song1, song2, song3]
    db.library.replace_song_tags(
        song1,
        [
            SongTagAssignment(name="nom:genre", value="rock", namespace="nom", confidence=0.88, source="ml"),
        ],
    )
    # Moods belong to the mood writer; an ordinary tag write leaves them alone.
    for song, mood in ((song1, "happy"), (song2, "sad")):
        db.library.tags.replace_mood_tags(song, MoodAssignments(strict=(mood,)), CalibrationMoodMarker.uncalibrated())

    # Create 1 scan record for library 1 via start_scan.
    scan = db.library.start_scan(lib1, scan_type="full", started_at=now_ms_val.value - 60000)
    created["scans"] = [scan]

    yield created

    # Cleanup after test
    _cleanup_seed_data(db)


def _cleanup_seed_data(db: Database) -> None:
    """Remove all seed data from the database via the sealed domain facade.

    Called before and after each test to ensure isolation. Removes libraries
    (cascades to songs, folders, and scans), then cleans up orphaned tags.
    """
    try:
        for lib in db.library.list_libraries():
            db.library.remove_library(lib)
        db.library.admin_cleanup_orphaned_tags()
    except Exception:
        # If cleanup fails, continue (test database will be recreated)
        pass
