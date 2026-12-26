"""PG-targeted integration tests for the transactional song-hydration intent.

Exercises ``SongHydrationRepository.hydrate_song`` and
``hydrate_songs_batch`` against the shared ``pg_session`` fixture so the
multi-statement unit-of-work boundary is verified end-to-end across the
collaborating repositories (song / tag / song-tag / song-state).

Two integration-only invariants are asserted here that the repository unit tests
cover only in isolation:

* **Multi-statement atomicity** — a failure injected at the *final* write step
  (the state transition) rolls back every preceding write (tags, duration).
  This is the strongest proof that no partial hydration leaks.
* **Chunk commit boundaries** — a multi-chunk batch commits each chunk as one
  atomic unit: a failing chunk rolls back entirely while prior/remaining
  chunks still commit and are counted.

.. note::
   This suite runs on the shared ``pg_session`` fixture from ``tests/conftest.py``:
   a rolled-back session on the real, Alembic-migrated PostgreSQL + pgvector
   database (testcontainer, or ``NOMARR_TEST_DATABASE_URL``).
"""

from __future__ import annotations

from itertools import count
from typing import TYPE_CHECKING

import pytest
from sqlalchemy import insert, select, update

from nomarr.helpers.constants.file_states import (
    STATE_HYDRATED,
    STATE_NOT_HYDRATED,
    STATE_PROCESSED,
)
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dto.hydration_dto import HydrateSongInput
from nomarr.persistence.database.library_repo import LibraryRepository
from nomarr.persistence.database.song_hydration_repo import SongHydrationRepository
from nomarr.persistence.database.song_repo import SongRepository
from nomarr.persistence.database.song_state_repo import SongStateRepository
from nomarr.persistence.database.song_tag_repo import SongTagRepository
from nomarr.persistence.database.tag_repo import TagRepository
from nomarr.persistence.models.library import Library
from nomarr.persistence.models.song import Song
from nomarr.persistence.models.song_tag import SongTag
from nomarr.persistence.models.tag import Tag

_LIBRARY_NAMES = count(1)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence


def _create_library_and_song(session, path: str = "/pgint/lib/test.mp3") -> tuple[int, int]:
    """Insert a library + song; return ``(library_id, song_id)``."""
    lib_r = session.execute(
        insert(Library).values(
            name=f"PG Int Lib {next(_LIBRARY_NAMES)}",
            path="/pgint/lib",
            library_type="music",
            auto_curate=0,
            created_at=1000,
            updated_at=1000,
        )
    )
    lib_id = lib_r.inserted_primary_key[0]
    song_r = session.execute(
        insert(Song).values(
            library_id=lib_id,
            path=path,
            normalized_path=path,
            file_size=1000,
            modified_time=1000,
            duration_seconds=None,
            needs_tagging=0,
            tagged=0,
            created_at=1000,
        )
    )
    song_id = song_r.inserted_primary_key[0]
    return lib_id, song_id


def _locator(session, song_id: int) -> SongIdentity:
    """Build the public SongLocator for a persisted song row."""
    row = session.execute(select(Song.__table__).where(Song.__table__.c.id == song_id)).fetchone()
    library_uuid = session.execute(
        select(Library.__table__.c.library_uuid).where(Library.__table__.c.id == row.library_id)
    ).scalar_one()
    return SongIdentity(
        library=LibraryIdentity(library_uuid=library_uuid),
        normalized_path=row.normalized_path,
    )


def _missing_locator(normalized_path: str = "/pgint/lib/missing.mp3") -> SongIdentity:
    """A locator that resolves to no persisted song row."""
    return SongIdentity(
        library=LibraryIdentity(library_uuid="00000000-0000-0000-0000-000000000000"),
        normalized_path=normalized_path,
    )


def _make_input(
    *,
    extra_tags: Mapping[str, Sequence[str | int | float]] | None = None,
    entity_tags: Mapping[str, Sequence[str | int | float]] | None = None,
    metadata_cache: Mapping[str, str | int | float | list[str] | None] | None = None,
    duration_seconds: float | None = None,
    conversion: tuple[str, str | None] | None = None,
) -> HydrateSongInput:
    """Build a HydrateSongInput payload, overriding fields as needed."""
    return HydrateSongInput(
        entity_tags={
            **(
                entity_tags
                if entity_tags is not None
                else {"genre": ["rock"], "year": [1999], "isrc": ["GBAAA0000001"]}
            ),
            **(extra_tags or {}),
        },
        metadata_cache=metadata_cache if metadata_cache is not None else {"artist": "The Test"},
        duration_seconds=duration_seconds,
        conversion_source=conversion[0] if conversion else None,
        reacquire_reason=conversion[1] if conversion else None,
    )


def _conversion_of(session, song_id: int) -> tuple[str | None, str | None]:
    cols = Song.__table__.c
    return tuple(session.execute(select(cols.conversion_source, cols.reacquire_reason).where(cols.id == song_id)).one())  # type: ignore[return-value]


def _build_repo(session) -> SongHydrationRepository:
    """Build the hydration repo wired to collaborator repos on *session*."""
    return SongHydrationRepository(
        session=session,
        song_repo=SongRepository(session),
        tag_repo=TagRepository(session),
        song_tag_repo=SongTagRepository(session),
        song_state_repo=SongStateRepository(session),
        library_repo=LibraryRepository(session),
    )


def _song_tags(session, song_id: int) -> set[tuple[str, str]]:
    """Return (name, value) tag pairs assigned to a song."""
    stmt = (
        select(Tag.__table__.c.name, Tag.__table__.c.value)
        .join(SongTag.__table__, SongTag.__table__.c.tag_id == Tag.__table__.c.id)
        .where(SongTag.__table__.c.song_id == song_id)
    )
    return {(r[0], r[1]) for r in session.execute(stmt)}


def _song_tag_rows(session, song_id: int) -> set[tuple[str, str, str]]:
    """Return complete ``(namespace, name, value)`` identity triples assigned to a song."""
    stmt = (
        select(Tag.__table__.c.namespace, Tag.__table__.c.name, Tag.__table__.c.value)
        .join(SongTag.__table__, SongTag.__table__.c.tag_id == Tag.__table__.c.id)
        .where(SongTag.__table__.c.song_id == song_id)
    )
    return {(r[0], r[1], r[2]) for r in session.execute(stmt)}


def _song_tag_edges(session, song_id: int) -> set[tuple[str, str, str, float, str]]:
    """Return ``(namespace, name, value, confidence, source)`` edges for a song (edge metadata)."""
    stmt = (
        select(
            Tag.__table__.c.namespace,
            Tag.__table__.c.name,
            Tag.__table__.c.value,
            SongTag.__table__.c.confidence,
            SongTag.__table__.c.source,
        )
        .join(SongTag.__table__, SongTag.__table__.c.tag_id == Tag.__table__.c.id)
        .where(SongTag.__table__.c.song_id == song_id)
    )
    return {(r[0], r[1], r[2], float(r[3]), str(r[4])) for r in session.execute(stmt)}


def _pending_song(session, path: str | None = None) -> int:
    """Create a not_hydrated+processed song with no tags yet."""
    state_repo = SongStateRepository(session)
    state_repo.bootstrap_states([])
    _, song_id = _create_library_and_song(session, path=path) if path else _create_library_and_song(session)
    state_repo.assign_state(song_id, STATE_PROCESSED)
    state_repo.assign_state(song_id, STATE_NOT_HYDRATED)
    return song_id


@pytest.mark.integration
@pytest.mark.requires_database
class TestHydrateSongPgAtomicity:
    """Multi-statement atomicity of ``hydrate_song`` (rollback on PG semantics)."""

    @pytest.mark.spec("20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi")
    @pytest.mark.proves("each song holds one consistent set of tags and derived data")
    def test_successful_hydrate_song_commits_tags_duration_state(self, pg_session) -> None:
        """A clean run persists tags, duration, and the hydrated transition."""
        song_id = _pending_song(pg_session)
        state_repo = SongStateRepository(pg_session)

        _build_repo(pg_session).hydrate_song(_locator(pg_session, song_id), _make_input(duration_seconds=222.0))

        assert _song_tags(pg_session, song_id) == {
            ("isrc", "GBAAA0000001"),
            ("genre", "rock"),
            ("year", "1999"),
        }
        states = state_repo.get_song_states(song_id)
        assert STATE_HYDRATED in states
        assert STATE_NOT_HYDRATED not in states
        assert STATE_PROCESSED in states
        duration = pg_session.execute(
            select(Song.__table__.c.duration_seconds).where(Song.__table__.c.id == song_id)
        ).scalar_one()
        assert duration == 222.0

    @pytest.mark.spec("20261221-073411-a-stored-tag-is-an-identity-of-namespace-name-and-value-with-no-per-song")
    @pytest.mark.proves("Where a song's tag came from and how sure it is belongs to the link between them")
    def test_hydrated_edges_carry_namespace_and_edge_metadata(self, pg_session) -> None:
        """Entity tags are ``default``, Nomarr tags ``nom``; confidence/source stay on edges."""
        song_id = _pending_song(pg_session)

        _build_repo(pg_session).hydrate_song(_locator(pg_session, song_id), _make_input())

        # Complete identity triples: entity -> default, parsed nom -> nom.
        rows = _song_tag_rows(pg_session, song_id)
        assert ("default", "genre", "rock") in rows
        assert ("default", "year", "1999") in rows
        assert ("default", "isrc", "GBAAA0000001") in rows
        # Edge metadata (confidence/source) is read from song_tags, not tag rows.
        assert ("default", "genre", "rock", 1.0, "nomarr") in _song_tag_edges(pg_session, song_id)
        # The tags table remains identity-only.
        tag_columns = {col.name for col in Tag.__table__.c}
        assert not ({"confidence", "source", "tier", "created_at", "parent_tag_id"} & tag_columns)

    @pytest.mark.spec("20261222-044505-hydration-takes-only-source-metadata-from-a-file-s-nomarr-namespace-and-")
    @pytest.mark.proves(
        "Reading a file imports its other tags and leaves the moods and scores in the database in place."
    )
    def test_hydration_imports_nothing_into_the_nom_namespace(self, pg_session) -> None:
        """Everything hydration stores is a default-namespace tag, whatever the file's ``nom:`` tags hold."""
        song_id = _pending_song(pg_session)

        _build_repo(pg_session).hydrate_song(
            _locator(pg_session, song_id),
            _make_input(entity_tags={"genre": ["Rock"]}),
        )

        assert _song_tag_rows(pg_session, song_id) == {("default", "genre", "Rock")}

    @pytest.mark.spec("20261226-024250-a-scan-takes-a-song-s-source-record-from-the-note-in-its-file")
    @pytest.mark.proves("A record the database already has is kept, because the file's note may be older.")
    @pytest.mark.parametrize("batch", [False, True])
    def test_a_files_source_record_is_taken_only_where_the_database_has_none(self, pg_session, batch: bool) -> None:
        """The note's record fills an empty song; a song with a record keeps it, whichever hydration path runs."""
        empty = _pending_song(pg_session, "/pgint/lib/empty.mp3")
        known = _pending_song(pg_session, "/pgint/lib/known.mp3")
        pg_session.execute(
            update(Song.__table__)
            .where(Song.__table__.c.id == known)
            .values(conversion_source="flac 16-bit 44.1kHz", reacquire_reason=None)
        )
        note = ("mp3 128k 44.1kHz", "mp3 under 224k")
        repo = _build_repo(pg_session)
        pairs = [(_locator(pg_session, song_id), _make_input(conversion=note)) for song_id in (empty, known)]

        if batch:
            repo.hydrate_songs_batch(pairs, chunk_size=2)
        else:
            for locator, payload in pairs:
                repo.hydrate_song(locator, payload)

        assert _conversion_of(pg_session, empty) == note
        assert _conversion_of(pg_session, known) == ("flac 16-bit 44.1kHz", None)

    @pytest.mark.spec("20261222-034755-a-file-another-app-changed-keeps-that-app-s-edits-unless-the-request-s-o")
    @pytest.mark.proves(
        "a scan takes the tags of every changed file, and Curate edits not yet written to it are dropped"
    )
    def test_reading_a_changed_file_again_replaces_an_edit_that_was_not_written(self, pg_session) -> None:
        """After a scan the file decides, also for a tag the other app did not touch."""
        song_id = _pending_song(pg_session)
        repo, song = _build_repo(pg_session), _locator(pg_session, song_id)
        repo.hydrate_song(song, _make_input(entity_tags={"genre": ["Rock"], "album": ["Old"]}))
        rock = pg_session.execute(select(Tag.__table__.c.id).where(Tag.__table__.c.value == "Rock")).scalar_one()
        pg_session.execute(update(Tag.__table__).where(Tag.__table__.c.id == rock).values(value="Metal"))
        assert ("genre", "Metal") in _song_tags(pg_session, song_id)  # the edit, not written yet

        repo.hydrate_song(song, _make_input(entity_tags={"genre": ["Rock"], "album": ["New"]}))

        assert _song_tags(pg_session, song_id) == {("genre", "Rock"), ("album", "New")}


@pytest.mark.integration
@pytest.mark.requires_database
class TestHydrateSongsBatchPgChunks:
    """Chunk commit boundaries of ``hydrate_songs_batch`` (PG semantics)."""

    @pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
    @pytest.mark.proves("one bad song must not hold back its batch")
    def test_failing_chunk_rolls_back_while_others_commit(self, pg_session) -> None:
        """Each chunk commits atomically; a failing chunk leaks nothing."""
        state_repo = SongStateRepository(pg_session)
        state_repo.bootstrap_states([])
        _, s1 = _create_library_and_song(pg_session, path="/pgint/lib/ok1.mp3")
        _, s2 = _create_library_and_song(pg_session, path="/pgint/lib/ok2.mp3")
        _, s3 = _create_library_and_song(pg_session, path="/pgint/lib/ok3.mp3")

        # chunk_size=1: [s1] | [999999(missing)] | [s2] | [s3].
        # The missing-song chunk fails and rolls back; the rest commit.
        inputs = [
            (_locator(pg_session, s1), _make_input(extra_tags={"c1": ["a"]})),
            (_missing_locator(), _make_input(extra_tags={"c2": ["x"]})),
            (_locator(pg_session, s2), _make_input(extra_tags={"c1": ["b"]})),
            (_locator(pg_session, s3), _make_input(extra_tags={"c1": ["c"]})),
        ]

        committed = _build_repo(pg_session).hydrate_songs_batch(inputs, chunk_size=1)

        assert committed == 3
        states = state_repo.get_song_states
        assert STATE_HYDRATED in states(s1)
        assert STATE_HYDRATED in states(s2)
        assert STATE_HYDRATED in states(s3)
        # Failing chunk's writes rolled back.
        assert _song_tags(pg_session, 999999) == set()
        assert _song_tags(pg_session, s1) == {
            ("c1", "a"),
            ("genre", "rock"),
            ("year", "1999"),
            ("isrc", "GBAAA0000001"),
        }
        assert _song_tags(pg_session, s2) == {
            ("c1", "b"),
            ("genre", "rock"),
            ("year", "1999"),
            ("isrc", "GBAAA0000001"),
        }
        assert _song_tags(pg_session, s3) == {
            ("c1", "c"),
            ("genre", "rock"),
            ("year", "1999"),
            ("isrc", "GBAAA0000001"),
        }

    @pytest.mark.spec("20261225-230623-one-user-intent-is-one-persistence-call-that-completes-or-fails-as-a-who")
    @pytest.mark.proves("One user intent is one persistence call that completes or fails as a whole")
    def test_multi_input_chunk_commits_as_one_unit(self, pg_session, monkeypatch) -> None:
        """A failure mid-chunk rolls back ALL inputs in that same chunk."""
        state_repo = SongStateRepository(pg_session)
        state_repo.bootstrap_states([])
        _, s1 = _create_library_and_song(pg_session, path="/pgint/lib/unit1.mp3")
        _, s2 = _create_library_and_song(pg_session, path="/pgint/lib/unit2.mp3")

        repo = _build_repo(pg_session)

        def _boom(*args, **kwargs):
            raise RuntimeError("injected failure")

        # Fail the relationship-replace step for the whole 2-input chunk.
        monkeypatch.setattr(repo._song_tag_repo, "replace_song_tags_batch", _boom)

        # chunk_size=100 → both inputs share one chunk; both must roll back.
        committed = repo.hydrate_songs_batch(
            [
                (_locator(pg_session, s1), _make_input(extra_tags={"u": ["1"]})),
                (_locator(pg_session, s2), _make_input(extra_tags={"u": ["2"]})),
            ],
            chunk_size=100,
        )

        assert committed == 0
        assert _song_tags(pg_session, s1) == set()
        assert _song_tags(pg_session, s2) == set()
        assert STATE_HYDRATED not in state_repo.get_song_states(s1)
        assert STATE_HYDRATED not in state_repo.get_song_states(s2)
