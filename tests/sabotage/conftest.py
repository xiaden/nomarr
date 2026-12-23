"""Shared fixtures for sabotage tests.

Provides session-scoped PostgreSQL container, Alembic migrations, Database instance,
and seed data factory. Mirrors tests/characterization/conftest.py fixtures.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongScanUpdate, SongUpsertInput
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment, TagRef
from nomarr.helpers.time_helper import now_ms

if TYPE_CHECKING:
    from nomarr.persistence.db import Database

# ---------------------------------------------------------------------------
# Function-scoped fixtures: seed data
# ---------------------------------------------------------------------------


@pytest.fixture()
def seed_data(db):
    """Insert seed data into the test database via the sealed domain facade.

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
        "tags": [],
        "scans": [],
    }

    # Create 2 libraries (domain values)
    lib1 = db.library.create_library(Library(name="TestLib1", root_path="/tmp/test1"))
    lib2 = db.library.create_library(Library(name="TestLib2", root_path="/tmp/test2"))
    created["libraries"] = [lib1, lib2]

    # Create 3 songs (2 in lib1, 1 in lib2); returns semantic locators.
    now_ms_val = now_ms()
    song1 = db.library.add_song_to_library(
        SongUpsertInput(
            library=LibraryIdentity(library_uuid=lib1.library_uuid or "", name=lib1.name, root_path=lib1.root_path),
            path="/tmp/test1/song1.flac",
            scan=SongScanUpdate(
                normalized_path="song1.flac",
                file_size=1024000,
                modified_time=now_ms_val.value,
                duration_seconds=180.5,
            ),
        )
    )
    song2 = db.library.add_song_to_library(
        SongUpsertInput(
            library=LibraryIdentity(library_uuid=lib1.library_uuid or "", name=lib1.name, root_path=lib1.root_path),
            path="/tmp/test1/song2.mp3",
            scan=SongScanUpdate(
                normalized_path="song2.mp3",
                file_size=512000,
                modified_time=now_ms_val.value,
                duration_seconds=240.0,
            ),
        )
    )
    song3 = db.library.add_song_to_library(
        SongUpsertInput(
            library=LibraryIdentity(library_uuid=lib2.library_uuid or "", name=lib2.name, root_path=lib2.root_path),
            path="/tmp/test2/song3.flac",
            scan=SongScanUpdate(
                normalized_path="song3.flac",
                file_size=2048000,
                modified_time=now_ms_val.value,
                duration_seconds=300.0,
            ),
        )
    )
    created["songs"] = [song1, song2, song3]

    # Create 5 tags via the domain identity (never a storage id).
    tag1 = db.library.ensure_tag(TagRef(name="nom:mood-strict", value="happy", namespace="nom"))
    tag2 = db.library.ensure_tag(TagRef(name="nom:mood-strict", value="sad", namespace="nom"))
    tag3 = db.library.ensure_tag(TagRef(name="nom:genre", value="rock", namespace="nom"))
    tag4 = db.library.ensure_tag(TagRef(name="nom:genre", value="jazz", namespace="nom"))
    tag5 = db.library.ensure_tag(TagRef(name="nom:tempo", value="fast", namespace="nom"))
    created["tags"] = [tag1, tag2, tag3, tag4, tag5]

    # Assign tags to songs via the natural identity + domain assignments.
    db.library.replace_song_tags(
        song1,
        [
            SongTagAssignment(name="nom:mood-strict", value="happy", namespace="nom", confidence=0.95, source="ml"),
            SongTagAssignment(name="nom:genre", value="rock", namespace="nom", confidence=0.88, source="ml"),
        ],
    )
    db.library.replace_song_tags(
        song2,
        [
            SongTagAssignment(name="nom:mood-strict", value="sad", namespace="nom", confidence=0.72, source="ml"),
        ],
    )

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
