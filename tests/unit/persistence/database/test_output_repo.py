"""Unit tests for OutputRepo."""

from __future__ import annotations

import pytest
from sqlalchemy import insert

from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.persistence.database.library_repo import LibraryRepository
from nomarr.persistence.database.output_repo import OutputRepo
from nomarr.persistence.database.song_repo import SongRepository
from nomarr.persistence.models.library import Library
from nomarr.persistence.models.song import Song

_LIBRARY_UUID = "2b202d70-24f8-5ecc-8ec9-be6a83da5fd7"


def _make_repo(session) -> OutputRepo:
    """Build an OutputRepo with the identity resolvers it needs (ADR-048)."""
    return OutputRepo(
        session,
        library_repo=LibraryRepository(session),
        song_repo=SongRepository(session),
    )


def _song_identity(normalized_path: str) -> SongIdentity:
    return SongIdentity(
        library=LibraryIdentity(library_uuid=_LIBRARY_UUID, name="Test Library", root_path="/music/test"),
        normalized_path=normalized_path,
    )


def _insert_library(session) -> int:
    """Insert a library row (with its immutable uuid) and return its id."""
    stmt = (
        insert(Library)
        .values(
            name="Test Library",
            path="/music/test",
            library_uuid=_LIBRARY_UUID,
            library_type="music",
            auto_curate=0,
            created_at=1000,
            updated_at=1000,
        )
        .returning(Library.id)
    )
    result = session.execute(stmt)
    return int(result.scalar_one())


def _insert_song(session, library_id: int) -> int:
    """Insert a song row and return its id."""
    stmt = (
        insert(Song)
        .values(
            library_id=library_id,
            path="/music/test/file.mp3",
            normalized_path="/music/test/file.mp3",
            file_size=1024,
            modified_time=1000,
            created_at=1000,
        )
        .returning(Song.id)
    )
    result = session.execute(stmt)
    return int(result.scalar_one())


@pytest.mark.unit
@pytest.mark.integration
@pytest.mark.requires_database
class TestOutputRepo:
    """Tests for OutputRepo CRUD and query methods."""
