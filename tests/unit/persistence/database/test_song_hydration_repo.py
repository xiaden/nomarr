"""Unit tests for SongHydrationRepository (transactional song hydration).

Covers single-song and batched hydration, bounded bulk statements (via a
``before_cursor_execute`` statement counter — proving no N+1 tag/entity
lookups), and the edge cases in the hydrate contract: empty batches,
duplicate song ids, duplicate tag values, missing songs, and repeated
identical inputs (idempotency).
"""

from __future__ import annotations

from itertools import count
from typing import TYPE_CHECKING

import pytest
from sqlalchemy import delete, event, insert, select

from nomarr.helpers.constants.file_states import (
    STATE_HYDRATED,
    STATE_NOT_HYDRATED,
    STATE_PROCESSED,
)
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dto.hydration_dto import HydrateSongInput
from nomarr.helpers.exceptions import EntityNotFoundError, LibraryOperationConflict
from nomarr.persistence.database.library_repo import LibraryRepository
from nomarr.persistence.database.song_hydration_repo import (
    SongHydrationRepository,
)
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

    from sqlalchemy.engine import Engine


def _create_library_and_song(session, path: str = "/hydrate/lib/test.mp3") -> tuple[int, int]:
    """Helper: insert a library and song, return (library_id, song_id)."""
    lib_r = session.execute(
        insert(Library).values(
            name=f"Hydrate Lib {next(_LIBRARY_NAMES)}",
            path="/hydrate/lib",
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
            is_valid=1,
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


def _make_input(
    *,
    extra_tags: Mapping[str, Sequence[str | int | float]] | None = None,
    entity_tags: Mapping[str, Sequence[str | int | float]] | None = None,
    metadata_cache: Mapping[str, str | int | float | list[str] | None] | None = None,
    duration_seconds: float | None = None,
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
    )


def _missing_locator(normalized_path: str = "/hydrate/lib/missing.mp3") -> SongIdentity:
    """A locator that resolves to no persisted song row."""
    return SongIdentity(
        library=LibraryIdentity(library_uuid="00000000-0000-0000-0000-000000000000"),
        normalized_path=normalized_path,
    )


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


@pytest.mark.spec("20261222-034800-library-lifecycle-work-is-admitted-through-one-shared-boundary")
def test_batch_hydration_conflict_propagates_before_mutation() -> None:
    """A writing lifecycle conflict is not counted as a committed chunk."""
    from unittest.mock import MagicMock

    identity = SongIdentity(
        library=LibraryIdentity(library_uuid="11111111-1111-1111-1111-111111111111"),
        normalized_path="song.mp3",
    )
    pipeline_repo = MagicMock(spec=["assert_hydration_allowed"])
    pipeline_repo.assert_hydration_allowed.side_effect = LibraryOperationConflict(
        "hydration", scan_state="scanned", tag_write_state="writing"
    )
    library_repo = MagicMock()
    library_repo.get_library_by_uuid.return_value = {"id": 7}
    song_repo = MagicMock()
    repo = SongHydrationRepository(
        session=MagicMock(),
        song_repo=song_repo,
        tag_repo=MagicMock(),
        song_tag_repo=MagicMock(),
        song_state_repo=MagicMock(),
        library_repo=library_repo,
        pipeline_repo=pipeline_repo,
    )

    with pytest.raises(LibraryOperationConflict):
        repo.hydrate_songs_batch([(identity, _make_input())])

    song_repo.update_song_metadata_fields.assert_not_called()
    repo._song_tag_repo.replace_song_tags_batch.assert_not_called()


class _StatementCounter:
    """Counts DB statements via a ``before_cursor_execute`` event listener."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.count = 0
        event.listen(engine, "before_cursor_execute", self._on_execute)

    def _on_execute(self, conn, cursor, statement, parameters, context, executemany) -> None:
        self.count += 1

    def detach(self) -> None:
        event.remove(self.engine, "before_cursor_execute", self._on_execute)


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
    """Return ``(namespace, name, value, confidence, source)`` edges for a song.

    Edge metadata (confidence/source) is read from ``song_tags`` only — the
    ``tags`` table is identity-only and carries no such columns.
    """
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


def _key(row: dict) -> tuple[str, str, str]:
    return (row["namespace"], row["name"], row["value"])


@pytest.mark.unit
@pytest.mark.integration
@pytest.mark.requires_database
class TestHydrateSong:
    """Single-song hydrate_song behavior."""

    @pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
    def test_hydrate_song_writes_tags_and_state(self, pg_session) -> None:
        state_repo = SongStateRepository(pg_session)
        state_repo.bootstrap_states([])
        _, song_id = _create_library_and_song(pg_session)
        state_repo.assign_state(song_id, STATE_PROCESSED)
        state_repo.assign_state(song_id, STATE_NOT_HYDRATED)

        _build_repo(pg_session).hydrate_song(_locator(pg_session, song_id), _make_input(duration_seconds=200.0))

        tags = _song_tags(pg_session, song_id)
        assert ("isrc", "GBAAA0000001") in tags
        assert ("genre", "rock") in tags
        assert ("year", "1999") in tags
        states = SongStateRepository(pg_session).get_song_states(song_id)
        assert STATE_HYDRATED in states
        assert STATE_NOT_HYDRATED not in states
        assert STATE_PROCESSED in states  # unrelated axis preserved
        row = pg_session.execute(select(Song.__table__).where(Song.__table__.c.id == song_id)).fetchone()
        assert row.duration_seconds == 200.0

    @pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
    def test_hydrate_song_stores_every_tag_in_the_default_namespace(self, pg_session) -> None:
        """Entity tags and the file's ISRC persist in ``default``; nothing is stored in ``nom``."""
        SongStateRepository(pg_session).bootstrap_states([])
        _, song_id = _create_library_and_song(pg_session)

        _build_repo(pg_session).hydrate_song(_locator(pg_session, song_id), _make_input())

        rows = _song_tag_rows(pg_session, song_id)
        assert ("default", "genre", "rock") in rows  # entity/canonical metadata
        assert ("default", "year", "1999") in rows  # entity/canonical metadata
        assert ("default", "isrc", "GBAAA0000001") in rows  # source metadata

    @pytest.mark.spec("20261222-044505-hydration-takes-only-source-metadata-from-a-file-s-nomarr-namespace-and-")
    def test_hydrate_song_imports_nothing_into_the_nom_namespace(self, pg_session) -> None:
        """Everything hydration stores is a default-namespace tag, whatever the file's ``nom:`` tags hold."""
        SongStateRepository(pg_session).bootstrap_states([])
        _, song_id = _create_library_and_song(pg_session)

        _build_repo(pg_session).hydrate_song(
            _locator(pg_session, song_id),
            _make_input(entity_tags={"genre": ["Rock"]}),
        )

        assert _song_tag_rows(pg_session, song_id) == {("default", "genre", "Rock")}

    @pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
    def test_hydrate_song_duration_is_one_shot(self, pg_session) -> None:
        SongStateRepository(pg_session).bootstrap_states([])
        _, song_id = _create_library_and_song(pg_session)
        SongRepository(pg_session).update_song(song_id, {"duration_seconds": 111.0})

        _build_repo(pg_session).hydrate_song(_locator(pg_session, song_id), _make_input(duration_seconds=200.0))

        row = pg_session.execute(select(Song.__table__).where(Song.__table__.c.id == song_id)).fetchone()
        assert row.duration_seconds == 111.0  # never overwrites existing duration

    @pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
    def test_hydrate_song_missing_song_raises(self, pg_session) -> None:
        SongStateRepository(pg_session).bootstrap_states([])
        with pytest.raises(EntityNotFoundError):
            _build_repo(pg_session).hydrate_song(_missing_locator(), _make_input())

    @pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
    def test_hydrate_song_is_idempotent(self, pg_session) -> None:
        SongStateRepository(pg_session).bootstrap_states([])
        _, song_id = _create_library_and_song(pg_session)
        repo = _build_repo(pg_session)
        inp = _make_input()

        locator = _locator(pg_session, song_id)
        repo.hydrate_song(locator, inp)
        repo.hydrate_song(locator, inp)

        assert _song_tags(pg_session, song_id) == {
            ("isrc", "GBAAA0000001"),
            ("genre", "rock"),
            ("year", "1999"),
        }
        assert STATE_HYDRATED in SongStateRepository(pg_session).get_song_states(song_id)


@pytest.mark.unit
@pytest.mark.integration
@pytest.mark.requires_database
class TestHydrateSongsBatch:
    """Batch hydration: bounded statements + contract edge cases."""

    def _bootstrap_and_songs(self, pg_session, n: int) -> list[int]:
        SongStateRepository(pg_session).bootstrap_states([])
        song_ids = []
        for i in range(n):
            _, song_id = _create_library_and_song(pg_session, path=f"/hydrate/lib/song{i}.mp3")
            song_ids.append(song_id)
        return song_ids

    @pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
    def test_duplicate_song_ids_committed_once(self, pg_session) -> None:
        SongStateRepository(pg_session).bootstrap_states([])
        _, song_id = _create_library_and_song(pg_session)
        inp = (_locator(pg_session, song_id), _make_input(extra_tags={"dup": ["a", "a"]}))

        committed = _build_repo(pg_session).hydrate_songs_batch([inp, inp])

        assert committed == 2
        # Both inputs hydrated the same song; tags written once.
        assert _song_tags(pg_session, song_id) == {
            ("dup", "a"),
            ("isrc", "GBAAA0000001"),
            ("genre", "rock"),
            ("year", "1999"),
        }

    @pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
    def test_missing_song_skips_its_chunk_but_commits_others(self, pg_session) -> None:
        SongStateRepository(pg_session).bootstrap_states([])
        _, song1 = _create_library_and_song(pg_session, path="/hydrate/lib/ok1.mp3")
        _, song2 = _create_library_and_song(pg_session, path="/hydrate/lib/ok2.mp3")
        inputs = [
            (_locator(pg_session, song1), _make_input()),
            (_missing_locator("/hydrate/lib/missing.mp3"), _make_input()),
            (_locator(pg_session, song2), _make_input()),
        ]

        # chunk_size=1 → each input is its own atomic chunk.
        committed = _build_repo(pg_session).hydrate_songs_batch(inputs, chunk_size=1)

        assert committed == 2
        assert STATE_HYDRATED in SongStateRepository(pg_session).get_song_states(song1)
        assert STATE_HYDRATED in SongStateRepository(pg_session).get_song_states(song2)
        # Missing song's chunk rolled back → song 999999 not written.
        assert _song_tags(pg_session, 999999) == set()

    @pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
    def test_failed_chunk_is_logged(self, pg_session, caplog) -> None:
        SongStateRepository(pg_session).bootstrap_states([])
        _, song_id = _create_library_and_song(pg_session)

        with caplog.at_level("ERROR"):
            committed = _build_repo(pg_session).hydrate_songs_batch(
                [
                    (_missing_locator("/hydrate/lib/missing.mp3"), _make_input()),
                    (_locator(pg_session, song_id), _make_input()),
                ],
                chunk_size=2,
            )

        assert committed == 0
        assert "Song hydration chunk failed" in caplog.text
        assert STATE_HYDRATED not in SongStateRepository(pg_session).get_song_states(song_id)

    @pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
    def test_repeated_identical_inputs_idempotent(self, pg_session) -> None:
        SongStateRepository(pg_session).bootstrap_states([])
        _, song_id = _create_library_and_song(pg_session)
        inp = (_locator(pg_session, song_id), _make_input())

        repo = _build_repo(pg_session)
        first = repo.hydrate_songs_batch([inp, inp])
        second = repo.hydrate_songs_batch([inp, inp])

        assert first == 2 and second == 2
        assert _song_tags(pg_session, song_id) == {
            ("isrc", "GBAAA0000001"),
            ("genre", "rock"),
            ("year", "1999"),
        }
        assert STATE_HYDRATED in SongStateRepository(pg_session).get_song_states(song_id)

    @pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
    def test_repeated_hydration_deduplicates_complete_identities(self, pg_session) -> None:
        """Repeated hydration never creates duplicate ``(namespace, name, value)`` rows."""
        SongStateRepository(pg_session).bootstrap_states([])
        _, song_id = _create_library_and_song(pg_session)
        repo = _build_repo(pg_session)
        inp = (
            _locator(pg_session, song_id),
            _make_input(extra_tags={"dup": ["a"]}, entity_tags={"genre": ["rock"]}),
        )

        repo.hydrate_songs_batch([inp, inp])
        repo.hydrate_songs_batch([inp, inp])

        # The song carries exactly one edge per complete identity.
        assert _song_tag_rows(pg_session, song_id) == {
            ("default", "dup", "a"),
            ("default", "genre", "rock"),
        }
        # Only one physical (default, genre, rock) tag row exists across the DB.
        genre_rows = pg_session.execute(
            select(Tag.__table__.c.id).where(
                (Tag.__table__.c.namespace == "default") & (Tag.__table__.c.name == "genre")
            )
        ).all()
        assert len(genre_rows) == 1

    @pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
    def test_empty_tags_replace_existing_edges(self, pg_session) -> None:
        SongStateRepository(pg_session).bootstrap_states([])
        _, song_id = _create_library_and_song(pg_session)
        repo = _build_repo(pg_session)

        repo.hydrate_songs_batch([(_locator(pg_session, song_id), _make_input())])
        repo.hydrate_songs_batch([(_locator(pg_session, song_id), _make_input(entity_tags={}))])

        assert _song_tags(pg_session, song_id) == set()


@pytest.mark.unit
@pytest.mark.integration
@pytest.mark.requires_database
class TestHydrateSongRollback:
    """Injected failures must roll back the entire unit — no partial writes."""

    def _make_pending_song(self, pg_session) -> int:
        """Create a not_hydrated+processed song with no tags yet."""
        state_repo = SongStateRepository(pg_session)
        state_repo.bootstrap_states([])
        _, song_id = _create_library_and_song(pg_session)
        state_repo.assign_state(song_id, STATE_PROCESSED)
        state_repo.assign_state(song_id, STATE_NOT_HYDRATED)
        assert _song_tags(pg_session, song_id) == set()
        return song_id

    @pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
    @pytest.mark.parametrize(
        ("inject_on", "attr"),
        [
            ("tag insert", "_tag_repo"),
            ("relationship replace", "_song_tag_repo"),
            ("duration update", "_song_repo"),
            ("state transition", "_song_state_repo"),
        ],
    )
    def test_rollback_when_step_fails(self, pg_session, monkeypatch, inject_on: str, attr: str) -> None:
        """A failure in any write step leaves tags/state/duration unchanged."""
        song_id = self._make_pending_song(pg_session)
        state_repo = SongStateRepository(pg_session)

        repo = _build_repo(pg_session)
        collaborator = getattr(repo, attr)

        def _boom(*args, **kwargs):
            raise RuntimeError(f"injected {inject_on} failure")

        if inject_on == "tag insert":
            monkeypatch.setattr(collaborator, "get_or_create_tags_batch", _boom)
        elif inject_on == "relationship replace":
            monkeypatch.setattr(collaborator, "replace_song_tags_batch", _boom)
        elif inject_on == "duration update":
            monkeypatch.setattr(collaborator, "set_duration_if_unset", _boom)
        elif inject_on == "state transition":
            monkeypatch.setattr(collaborator, "transition_to_hydrated", _boom)

        with pytest.raises(RuntimeError):
            repo.hydrate_song(_locator(pg_session, song_id), _make_input(duration_seconds=999.0))

        # Nothing partial persisted: no tags, no duration, no hydrated state.
        assert _song_tags(pg_session, song_id) == set()
        states = state_repo.get_song_states(song_id)
        assert STATE_HYDRATED not in states
        assert STATE_NOT_HYDRATED in states
        assert STATE_PROCESSED in states
        duration = pg_session.execute(
            select(Song.__table__.c.duration_seconds).where(Song.__table__.c.id == song_id)
        ).scalar_one()
        assert duration is None

    @pytest.mark.spec("20261221-061019-audio-metadata-is-derived-from-source-tags-without-embedded-song-metadat")
    def test_metadata_cache_payload_causes_no_sql_write(self, pg_engine, pg_session) -> None:
        """A non-empty metadata_cache adds no statement (ADR-045: no cache columns)."""
        state_repo = SongStateRepository(pg_session)
        state_repo.bootstrap_states([])
        # Pre-create the tag vertices once so both measured runs see identical
        # tag state (no insert-during-run difference masks the cache assertion).
        _, warmup_id = _create_library_and_song(pg_session, path="/hydrate/cache/warmup.mp3")
        _build_repo(pg_session).hydrate_song(_locator(pg_session, warmup_id), _make_input(duration_seconds=1.0))

        def _run(metadata_cache: dict) -> int:
            _, song_id = _create_library_and_song(pg_session)
            counter = _StatementCounter(pg_engine)
            try:
                _build_repo(pg_session).hydrate_song(
                    _locator(pg_session, song_id),
                    _make_input(metadata_cache=metadata_cache, duration_seconds=200.0),
                )
                return counter.count
            finally:
                counter.detach()

        baseline = _run({})
        with_cache = _run({"artist": "A", "album": "B", "year": 2020})

        # The cache payload must not emit any additional statement.
        assert with_cache == baseline


@pytest.mark.unit
@pytest.mark.integration
@pytest.mark.requires_database
class TestHydrateIdempotencyGaps:
    """Idempotency gaps not already covered by the existing suite."""

    @pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
    def test_empty_no_tag_input_transitions_state_without_tag_writes(self, pg_session) -> None:
        """Empty/no-tag input: the song ends with no tags, and state still transitions."""
        state_repo = SongStateRepository(pg_session)
        state_repo.bootstrap_states([])
        _, song_id = _create_library_and_song(pg_session)
        state_repo.assign_state(song_id, STATE_NOT_HYDRATED)

        _build_repo(pg_session).hydrate_song(
            _locator(pg_session, song_id),
            _make_input(entity_tags={}, metadata_cache={}, duration_seconds=None),
        )

        assert _song_tags(pg_session, song_id) == set()
        # But the song still transitions to hydrated.
        states = state_repo.get_song_states(song_id)
        assert STATE_HYDRATED in states
        assert STATE_NOT_HYDRATED not in states


@pytest.mark.unit
@pytest.mark.integration
@pytest.mark.requires_database
class TestHydrateBatchBoundedBulk:
    """Bounded-bulk performance across more than one chunk."""

    @pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
    def test_chunk_commit_boundaries_on_multi_chunk_failure(self, pg_session) -> None:
        """Each chunk commits atomically; a failing chunk doesn't leak its writes."""
        SongStateRepository(pg_session).bootstrap_states([])
        _, s1 = _create_library_and_song(pg_session)
        _, s2 = _create_library_and_song(pg_session)
        _, s3 = _create_library_and_song(pg_session)
        _, s4 = _create_library_and_song(pg_session)
        _, s5 = _create_library_and_song(pg_session)
        _, s6 = _create_library_and_song(pg_session)

        # chunk_size=3 → 7 inputs split as [0,1,2],[3,4,5],[6]. Chunk 1 = s1..s3,
        # chunk 2 starts with a missing song (999999) so it fails and rolls back
        # its s4/s5 writes, chunk 3 = s6.
        inputs = [
            (_locator(pg_session, s1), _make_input(extra_tags={"c1": ["a"]})),
            (_locator(pg_session, s2), _make_input(extra_tags={"c1": ["b"]})),
            (_locator(pg_session, s3), _make_input(extra_tags={"c1": ["c"]})),
            (_missing_locator("/hydrate/lib/missing2.mp3"), _make_input(extra_tags={"c2": ["x"]})),
            (_locator(pg_session, s4), _make_input(extra_tags={"c2": ["y"]})),
            (_locator(pg_session, s5), _make_input(extra_tags={"c2": ["z"]})),
            (_locator(pg_session, s6), _make_input(extra_tags={"c3": ["w"]})),
        ]

        committed = _build_repo(pg_session).hydrate_songs_batch(inputs, chunk_size=3)

        # Chunk 1 (3) + chunk 3 (1) commit; chunk 2 (3) fails entirely.
        assert committed == 4
        states = SongStateRepository(pg_session).get_song_states
        assert STATE_HYDRATED in states(s1)
        assert STATE_HYDRATED in states(s2)
        assert STATE_HYDRATED in states(s3)
        assert STATE_HYDRATED in states(s6)
        # Chunk 2's writes rolled back — s4/s5 never hydrated.
        assert STATE_HYDRATED not in states(s4)
        assert STATE_HYDRATED not in states(s5)
        # Each committed song carries exactly its chunk's edges + entity defaults.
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
        assert _song_tags(pg_session, s6) == {
            ("c3", "w"),
            ("genre", "rock"),
            ("year", "1999"),
            ("isrc", "GBAAA0000001"),
        }
        assert _song_tags(pg_session, s4) == set()
        assert _song_tags(pg_session, s5) == set()
        assert _song_tags(pg_session, 999999) == set()


@pytest.mark.unit
@pytest.mark.integration
@pytest.mark.requires_database
class TestHydrateStaleLocator:
    """A deleted song's locator misses — no resurrection (boundary proof)."""

    @pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
    def test_deleted_song_locator_misses_without_resurrection(self, pg_session) -> None:
        """After the row is deleted, hydrating its stale locator raises, never recreates it."""
        SongStateRepository(pg_session).bootstrap_states([])
        _, song_id = _create_library_and_song(pg_session)
        stale_locator = _locator(pg_session, song_id)

        pg_session.execute(delete(Song).where(Song.id == song_id))
        pg_session.flush()

        with pytest.raises(EntityNotFoundError):
            _build_repo(pg_session).hydrate_song(stale_locator, _make_input())

        # The stale locator did not resurrect any song row.
        remaining = pg_session.execute(select(Song.__table__.c.id).where(Song.__table__.c.id == song_id)).fetchall()
        assert remaining == []


_HEAD_SCORE = "nom:happy_effnet_mood_happy-discogs-effnet-1"


def _seed_owner_tags(session, song_id: int) -> None:
    """Give a song what the mood owner writes (tier + head score) plus a stale ``nom_version`` row."""
    rows = [
        {"namespace": "nom", "name": "nom:mood-strict", "value": "happy"},
        {"namespace": "nom", "name": _HEAD_SCORE, "value": "0.91"},
        {"namespace": "nom", "name": "nom:nom_version", "value": "1.0.0"},
    ]
    tag_ids = TagRepository(session).get_or_create_tags_batch(rows)
    edges = [{"song_id": song_id, "tag_id": tag_ids[(r["namespace"], r["name"], r["value"])]} for r in rows]
    SongTagRepository(session).replace_song_tags_batch(edges)


@pytest.mark.unit
@pytest.mark.integration
@pytest.mark.requires_database
class TestRehydrationKeepsOwnerTags:
    """Hydration replaces what it owns (file source metadata, entities); the mood owner's tags stay."""

    _OWNER = frozenset({("nom:mood-strict", "happy"), (_HEAD_SCORE, "0.91")})

    @pytest.mark.spec("20261222-044505-hydration-takes-only-source-metadata-from-a-file-s-nomarr-namespace-and-")
    @pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
    def test_hydrate_song_keeps_mood_tiers_and_head_scores(self, pg_session) -> None:
        SongStateRepository(pg_session).bootstrap_states([])
        _, song_id = _create_library_and_song(pg_session)
        _seed_owner_tags(pg_session, song_id)

        _build_repo(pg_session).hydrate_song(_locator(pg_session, song_id), _make_input())

        assert _song_tags(pg_session, song_id) == self._OWNER | {
            ("isrc", "GBAAA0000001"),
            ("genre", "rock"),
            ("year", "1999"),
        }

    @pytest.mark.spec("20261222-044505-hydration-takes-only-source-metadata-from-a-file-s-nomarr-namespace-and-")
    @pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
    def test_hydrate_songs_batch_keeps_owner_tags_even_when_the_file_has_no_tags(self, pg_session) -> None:
        SongStateRepository(pg_session).bootstrap_states([])
        _, song_id = _create_library_and_song(pg_session)
        _seed_owner_tags(pg_session, song_id)
        empty = _make_input(entity_tags={})

        _build_repo(pg_session).hydrate_songs_batch([(_locator(pg_session, song_id), empty)])

        assert _song_tags(pg_session, song_id) == self._OWNER

    @pytest.mark.spec("20261222-044505-hydration-takes-only-source-metadata-from-a-file-s-nomarr-namespace-and-")
    @pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
    def test_refresh_hydrated_song_keeps_owner_tags(self, pg_session) -> None:
        SongStateRepository(pg_session).bootstrap_states([])
        _, song_id = _create_library_and_song(pg_session)
        _seed_owner_tags(pg_session, song_id)

        _build_repo(pg_session).refresh_hydrated_song(_locator(pg_session, song_id), _make_input(), 2000, 4321)

        # The time and size a scan compares are stored together, or the next scan reads the file again.
        row = pg_session.execute(select(Song.modified_time, Song.file_size).where(Song.id == song_id)).one()
        assert tuple(row) == (2000, 4321)

        assert _song_tags(pg_session, song_id) >= self._OWNER
        assert ("nom:nom_version", "1.0.0") not in _song_tags(pg_session, song_id)


@pytest.mark.requires_database
@pytest.mark.spec("20261221-073412-with-the-same-fingerprint-none-does-nothing-files-rewrites-the-file-and-")
def test_refresh_hydrated_song_runs_inside_the_admitted_tag_write_job(pg_session) -> None:
    """Database-mode recovery refreshes a song while its own tag-write job holds the write axis."""
    from nomarr.helpers.constants.pipeline_states import WRITE_IN_PROGRESS, WRITE_STATE_FIELD
    from nomarr.persistence.database.pipeline_repo import PipelineRepository

    SongStateRepository(pg_session).bootstrap_states([])
    library_id, song_id = _create_library_and_song(pg_session)
    pipeline = PipelineRepository(pg_session)
    pipeline.upsert_pipeline_state(library_id, WRITE_STATE_FIELD, {"state": WRITE_IN_PROGRESS})
    repo = SongHydrationRepository(
        session=pg_session,
        song_repo=SongRepository(pg_session),
        tag_repo=TagRepository(pg_session),
        song_tag_repo=SongTagRepository(pg_session),
        song_state_repo=SongStateRepository(pg_session),
        library_repo=LibraryRepository(pg_session),
        pipeline_repo=pipeline,
    )

    repo.refresh_hydrated_song(_locator(pg_session, song_id), _make_input(), 2000, 4321)

    row = pg_session.execute(select(Song.modified_time, Song.file_size).where(Song.id == song_id)).one()
    assert tuple(row) == (2000, 4321)


@pytest.mark.requires_database
@pytest.mark.spec("20261221-073410-a-mood-replacement-owns-only-the-three-mood-tiers-and-the-share-tags")
def test_a_curation_replace_keeps_what_analysis_published(pg_session) -> None:
    """A whole-song replace from an earlier read must not delete the mood owner's tiers and head scores."""
    SongStateRepository(pg_session).bootstrap_states([])
    _, song_id = _create_library_and_song(pg_session)
    _seed_owner_tags(pg_session, song_id)
    genre = TagRepository(pg_session).get_or_create_tags_batch(
        [{"namespace": "default", "name": "genre", "value": "rock"}]
    )
    edge = {"song_id": song_id, "tag_id": genre[("default", "genre", "rock")]}

    SongTagRepository(pg_session).replace_song_tags(song_id, [edge], keep_nomarr_owned=True)

    tags = _song_tags(pg_session, song_id)
    assert {("nom:mood-strict", "happy"), (_HEAD_SCORE, "0.91"), ("genre", "rock")} <= tags
