"""Atomic Song-move intent characterization on real PostgreSQL.

Real-DB proof of the ADR-048 move contract exercised end-to-end through
``db.library.move_library_song(SongPathUpdate)``:

- One atomic intent, addressed by the **source locator**
  ``SongIdentity(library, normalized_path)``, updates the existing row in place
  with every locator + scan field committing together, and returns the
  destination ``SongIdentity``.
- Song associations (the seed tag assignments) stay attached across a move —
  the move never inserts/deletes/recreates a row.
- A destination uniqueness conflict on ``(library_id, path)`` or
  ``(library_id, normalized_path)`` raises ``DuplicateEntityError`` (Postgres
  pgcode 23505) and rolls back the entire move, leaving the original row AND its
  associations unchanged (no partial row state).
- A missing/stale source locator returns ``None`` (a safe no-op miss) and
  fabricates no replacement.

Uses the real pgvector:pg17 container (PostgreSQL-only pgcode 23505 →
``DuplicateEntityError`` translation), so this
module is marked ``characterization`` + ``requires_database`` and runs only in
the CI ``database-tests`` job. It is NOT runnable in this workspace (no Docker);
it is authored as the concurrency/atomicity oracle the persistence layer
promises. Atomicity here is the single-``UPDATE``/single-commit guarantee — with
the container available this file documents and locks that property on a real
PostgreSQL engine.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest
from sqlalchemy import func, select

from nomarr.helpers.dataclasses.song_command_dataclass import (
    LibraryIdentity,
    SongIdentity,
    SongPathUpdate,
    SongScanUpdate,
)
from nomarr.helpers.exceptions import DuplicateEntityError
from nomarr.helpers.time_helper import now_ms
from nomarr.persistence.models.library import Library as LibraryRow
from nomarr.persistence.models.song import Song
from nomarr.persistence.models.song_tag import SongTag

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from nomarr.helpers.dataclasses.library_dataclass import Library
    from nomarr.persistence.db import Database

_SONG_TABLE = Song.__table__
_SONG_TAG_TABLE = SongTag.__table__


def _row(session: Session, song_id: int) -> dict:
    stmt = select(_SONG_TABLE).where(_SONG_TABLE.c.id == song_id)
    result = session.execute(stmt).first()
    assert result is not None, f"song {song_id} missing"
    return dict(result._mapping)


def _tag_assignment_count(session: Session, song_id: int) -> int:
    stmt = select(func.count()).select_from(_SONG_TAG_TABLE).where(_SONG_TAG_TABLE.c.song_id == song_id)
    return int(session.execute(stmt).scalar_one())


def _storage_song_id(session: Session, identity: SongIdentity) -> int:
    """Resolve a semantic locator for the test's raw row assertions."""
    resolved = session.execute(
        select(_SONG_TABLE.c.id)
        .join(LibraryRow.__table__, _SONG_TABLE.c.library_id == LibraryRow.__table__.c.id)
        .where(
            LibraryRow.__table__.c.library_uuid == identity.library.library_uuid,
            _SONG_TABLE.c.normalized_path == identity.normalized_path,
        )
    ).scalar_one()
    return int(resolved)


def _source_identity(library: Library, normalized_path: str) -> SongIdentity:
    """Build a source-locator ``SongIdentity`` from a domain ``Library`` value."""
    return SongIdentity(
        library=LibraryIdentity(
            library_uuid=library.library_uuid or "00000000-0000-0000-0000-000000000000",
            name=library.name,
            root_path=library.root_path,
        ),
        normalized_path=normalized_path,
    )


def _move_command(
    source: SongIdentity,
    path: str,
    *,
    normalized_path: str | None = None,
    scanned_at: int | None = None,
) -> SongPathUpdate:
    return SongPathUpdate(
        song_identity=source,
        new_path=path,
        scan=SongScanUpdate(
            normalized_path=normalized_path if normalized_path is not None else path,
            file_size=1024000,
            modified_time=now_ms().value,
            duration_seconds=180.5,
            scanned_at=scanned_at,
        ),
    )


@pytest.mark.characterization
@pytest.mark.requires_database
class TestSongMoveAtomicIntent:
    """End-to-end atomic move intent on real PostgreSQL."""

    def _seed_target(self, db: Database, inference_session: Session, seed_data: dict) -> tuple[int, SongIdentity]:
        """Return (private row id, source SongIdentity) for the first seed song.

        The private storage id is used here only to prove the row is updated in
        place; the move itself is addressed by the source locator.
        """
        identity = cast("SongIdentity", seed_data["song_identities"][0])
        lib1 = cast("Library", seed_data["libraries"][0])
        target_id = _storage_song_id(inference_session, identity)
        row = _row(inference_session, target_id)
        return target_id, _source_identity(lib1, row["normalized_path"])

    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    @pytest.mark.proves("keeping the song's tags and states")
    def test_move_updates_in_place_and_keeps_associations(
        self, db: Database, inference_session: Session, seed_data: dict
    ) -> None:
        """The move commits locator + scan together on the SAME row; the seed
        tag associations stay attached (no delete/recreate)."""
        target, source = self._seed_target(db, inference_session, seed_data)
        before = _row(inference_session, target)
        association_before = _tag_assignment_count(inference_session, target)
        assert association_before > 0, "seed song must carry tag associations to prove retention"

        destination = db.library.move_library_song(
            _move_command(
                source,
                "/tmp/test1/song1-moved.flac",
                normalized_path="song1-moved.flac",
                scanned_at=9000,
            )
        )

        # Success returns the destination locator; the source no longer resolves.
        assert destination is not None
        assert destination.library.name == "TestLib1"
        assert destination.normalized_path == "song1-moved.flac"
        after = _row(inference_session, target)
        # Same private row and owning library → updated in place.
        assert after["id"] == target
        assert after["library_id"] == before["library_id"]
        assert after["path"] == "/tmp/test1/song1-moved.flac"
        assert after["normalized_path"] == "song1-moved.flac"
        assert after["scanned_at"] == 9000
        # Associations stayed attached to the unchanged row.
        assert _tag_assignment_count(inference_session, target) == association_before

    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    @pytest.mark.spec("20261222-034800-persistence-is-synchronous-with-one-session-per-thread-and-translates-st")
    @pytest.mark.spec("20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c")
    @pytest.mark.proves("A path collision or a file changed during conversion leaves the original in place")
    def test_path_uniqueness_conflict_raises_and_leaves_no_partial_state(
        self, db: Database, inference_session: Session, seed_data: dict
    ) -> None:
        """Moving onto a sibling's path raises DuplicateEntityError and rolls back
        the whole move — locator and scan fields stay at their original values."""
        target, source = self._seed_target(db, inference_session, seed_data)
        sibling_path = _row(
            inference_session,
            _storage_song_id(inference_session, cast("SongIdentity", seed_data["song_identities"][1])),
        )["path"]
        before = _row(inference_session, target)
        association_before = _tag_assignment_count(inference_session, target)

        with pytest.raises(DuplicateEntityError):
            db.library.move_library_song(
                _move_command(
                    source,
                    sibling_path,
                    normalized_path=_row(
                        inference_session,
                        _storage_song_id(inference_session, cast("SongIdentity", seed_data["song_identities"][1])),
                    )["normalized_path"],
                    scanned_at=7777,
                )
            )

        after = _row(inference_session, target)
        for col in (
            "path",
            "normalized_path",
            "file_size",
            "modified_time",
            "duration_seconds",
            "scanned_at",
        ):
            assert after[col] == before[col], f"'{col}' must roll back on uniqueness conflict"
        assert _tag_assignment_count(inference_session, target) == association_before

    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    @pytest.mark.spec("20261222-034800-persistence-is-synchronous-with-one-session-per-thread-and-translates-st")
    @pytest.mark.spec("20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c")
    @pytest.mark.proves("A path collision or a file changed during conversion leaves the original in place")
    def test_normalized_path_uniqueness_conflict_rolls_back(
        self, db: Database, inference_session: Session, seed_data: dict
    ) -> None:
        """A collision on (library_id, normalized_path) — even with a distinct
        physical path — rolls back the whole move atomically."""
        target, source = self._seed_target(db, inference_session, seed_data)
        sibling_normalized = _row(
            inference_session,
            _storage_song_id(inference_session, cast("SongIdentity", seed_data["song_identities"][1])),
        )["normalized_path"]
        before = _row(inference_session, target)

        with pytest.raises(DuplicateEntityError):
            # Physically distinct destination but a normalized_path equal to a
            # same-library sibling's → (library_id, normalized_path) collision.
            db.library.move_library_song(
                _move_command(source, "/tmp/test1/physically-distinct.mp3", normalized_path=sibling_normalized)
            )

        after = _row(inference_session, target)
        assert after["normalized_path"] == before["normalized_path"]
        assert after["path"] == before["path"]

    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    @pytest.mark.proves("a well-formed token for a song that does not exist is 404")
    def test_stale_source_returns_none_without_replacement(
        self, db: Database, inference_session: Session, seed_data: dict
    ) -> None:
        """A missing/stale source locator is a None miss (ADR-048), not a
        LookupError; no replacement row is fabricated."""
        lib1 = cast("Library", seed_data["libraries"][0])
        stale_source = _source_identity(lib1, "never/existed.flac")

        result = db.library.move_library_song(
            _move_command(stale_source, "/tmp/test1/ghost.mp3", normalized_path="ghost.mp3")
        )

        assert result is None
        # No replacement row is fabricated for a stale/missing source locator.
        stmt = select(_SONG_TABLE).where(_SONG_TABLE.c.path == "/tmp/test1/ghost.mp3")
        assert inference_session.execute(stmt).first() is None
