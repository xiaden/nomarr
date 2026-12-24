"""Unit tests for OutputRepo."""

from __future__ import annotations

import pytest
from sqlalchemy import insert

from nomarr.persistence.database.library_repo import LibraryRepository
from nomarr.persistence.database.output_repo import OutputRepo
from nomarr.persistence.database.song_repo import SongRepository
from nomarr.persistence.models.library import Library
from nomarr.persistence.models.ml_output_stream import MlOutputStream
from nomarr.persistence.models.song import Song

_LIBRARY_UUID = "2b202d70-24f8-5ecc-8ec9-be6a83da5fd7"


def _make_repo(session) -> OutputRepo:
    """Build an OutputRepo with the identity resolvers it needs (ADR-048)."""
    return OutputRepo(
        session,
        library_repo=LibraryRepository(session),
        song_repo=SongRepository(session),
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


def _insert_song(session, library_id: int, path: str) -> int:
    """Insert a song row and return its id."""
    stmt = (
        insert(Song)
        .values(
            library_id=library_id,
            path=path,
            normalized_path=path,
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

    @pytest.mark.spec("20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded")
    @pytest.mark.proves("holds at most one batch of songs in memory at a time")
    def test_an_outputs_streams_arrive_in_batches_and_none_is_missed(self, pg_session, monkeypatch) -> None:
        """Calibration reads one output of every song; the songs of a later batch count as well."""
        monkeypatch.setattr("nomarr.persistence.database.output_repo.STREAM_READ_BATCH", 2)
        library_id = _insert_library(pg_session)
        songs = [_insert_song(pg_session, library_id, f"/music/test/{n}.mp3") for n in range(5)]
        for n, song_id in enumerate(songs):
            for output_id in ("out-1", "out-2"):
                pg_session.execute(
                    insert(MlOutputStream).values(
                        song_id=song_id, output_id=output_id, output_index=0, values=[n / 10], created_at=1000
                    )
                )

        streams = _make_repo(pg_session).iter_stream_values_for_output("out-1")

        assert list(streams) == [[0.0], [0.1], [0.2], [0.3], [0.4]]
