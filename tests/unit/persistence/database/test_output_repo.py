"""Unit tests for OutputRepo."""

from __future__ import annotations

import pytest
from sqlalchemy import insert

from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.persistence.database.library_repo import LibraryRepository
from nomarr.persistence.database.output_repo import OutputRepo
from nomarr.persistence.database.song_repo import SongRepository
from nomarr.persistence.models.library import Library
from nomarr.persistence.models.ml_model import MlModel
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


def _insert_model(session, model_id: str = "test_model") -> str:
    """Insert a model row and return its id."""
    stmt = (
        insert(MlModel)
        .values(
            id=model_id,
            model_type="genre",
            backbone_id="bb_1",
            enabled=1,
            created_at=1000,
            updated_at=1000,
        )
        .returning(MlModel.id)
    )
    result = session.execute(stmt)
    return str(result.scalar_one())


@pytest.mark.unit
@pytest.mark.integration
@pytest.mark.requires_database
class TestOutputRepo:
    """Tests for OutputRepo CRUD and query methods."""

    @pytest.mark.spec("20261221-061019-ml-inference-persistence-atomically-replaces-canonical-output-streams-an")
    def test_list_output_streams_for_song_round_trips(self, pg_session) -> None:
        """list_output_streams_for_song should round-trip canonical {output_id, values}."""
        lib_id = _insert_library(pg_session)
        song_id = _insert_song(pg_session, lib_id)

        repo = _make_repo(pg_session)
        repo.store_output_stream(song_id, output_id="output_a", values=[0.5, 0.6], output_index=0)
        repo.store_output_stream(song_id, output_id="output_b", values=[0.7, 0.8], output_index=1)

        results = repo.list_output_streams_for_song(_song_identity("/music/test/file.mp3"))
        assert len(results) == 2
        by_id = {r["output_id"]: r for r in results}
        assert by_id["output_a"]["values"] == [0.5, 0.6]
        assert by_id["output_a"]["output_index"] == 0
        assert by_id["output_b"]["values"] == [0.7, 0.8]
        assert by_id["output_b"]["output_index"] == 1

    @pytest.mark.spec("20261221-061019-ml-inference-persistence-atomically-replaces-canonical-output-streams-an")
    def test_delete_output_streams_for_song_scopes_to_song(self, pg_session) -> None:
        """delete_output_streams_for_song should remove only that song's streams."""
        lib_id = _insert_library(pg_session)
        song_id_1 = _insert_song(pg_session, lib_id)
        song_r = pg_session.execute(
            insert(Song)
            .values(
                library_id=lib_id,
                path="/music/test/stream2.mp3",
                normalized_path="/music/test/stream2.mp3",
                file_size=2048,
                modified_time=2000,
                created_at=2000,
            )
            .returning(Song.id)
        )
        song_id_2 = song_r.scalar_one()

        repo = _make_repo(pg_session)
        repo.store_output_stream(song_id_1, output_id="a", values=[1.0], output_index=0)
        repo.store_output_stream(song_id_2, output_id="b", values=[2.0], output_index=0)

        deleted = repo.delete_output_streams_for_song(song_id_1)
        assert deleted == 1
        assert repo.list_output_streams_for_song(_song_identity("/music/test/file.mp3")) == []
        assert len(repo.list_output_streams_for_song(_song_identity("/music/test/stream2.mp3"))) == 1
