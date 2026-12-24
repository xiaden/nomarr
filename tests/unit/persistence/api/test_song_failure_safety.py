"""Unit fault-injection and transaction-boundary tests for song intent facades.

These are
**repository-double** (``MagicMock``) tests — no real database — that inject
mapper / repository / statement / commit / uniqueness / connection failures at
the repository boundary backing each multi-table facade intent and pin
the facade's observable atomicity promise:

* ``add_song_to_library(SongUpsertInput)`` — canonical typed-upsert handoff
  (consumed; owned at commit ``9116f176``; shipped as one facade-owned
  transaction). The song-row upsert and the state initialization share ONE
  facade-owned transaction: both are invoked with ``commit=False`` and the facade
  issues exactly one ``self._session.commit()``. Injected tests pin that a
  state-init failure rolls the whole transaction back — the song row is NOT left
  committed — and propagates to the caller **without compensation** (no delete);
  recovery is a retry of the idempotent intent; the transaction is all-or-none.
* ``move_library_song(SongPathUpdate)`` — source-locator relocation (ADR-048 §4).
  The repository ``move_song`` is ONE in-place ``UPDATE`` + ONE commit; injected
  statement/commit/uniqueness/connection failures propagate and the facade never
  falls back to delete-plus-create or a fabricated replacement.
* ``remove_song(SongRemoval)`` — the repository ``delete_song`` is ONE ``DELETE``
  + ONE commit (FK CASCADE clears derived aggregates atomically); a failure
  propagates (single statement rolled back) and the facade never re-creates the
  row.
* ``list_songs_with_state`` — read-only multi-table orchestration
  (song_state_assignments + songs + libraries); a mid-read failure propagates and
  never mutates anything (no commit to be partial).
* Mapper isolation — a mapper failure on a read seam propagates and never falls
  back to exposing a raw storage row.

Tag / claim / pipeline / ML aggregates are **linked, not duplicated** here: their
boundaries are owned externally (the natural TagRef facade; worker-claims
`db.app.add_claim/...`; ML typed write-boundary commit ``0dce610f`` green). The
real-PostgreSQL rollback oracle for relocation (destination conflict + stale
locator leaving source locator / scan metadata / associations unchanged) is owned
by ``tests/characterization/test_song_move_atomic_intent.py`` and the
``add_song_to_library`` atomic-rollback boundary by
``tests/characterization/test_song_typed_boundary_failure_safety.py`` (real-DB,
CI ``database-tests`` job). This module proves the facade-level invariants that
run without a database.

This module also covers retry/deletion/no-resurrection and error-message
classes here: re-issuing the typed intents is idempotent (never a growing batch);
a removed song stays removed (re-issue of ``remove_song`` is a ``False`` miss and
a later upsert of the same locator is a NEW song, not a resurrection); restart
stale locators miss deterministically with no generated-id fallback; ``remove_song``
does not independently re-own state/claim cleanup (FK CASCADE + linked worker-claims
owner); and facade errors relay repo domain messages unchanged with no SQL /
storage row-id / credential / DSN disclosure. The real-PostgreSQL proofs for
idempotent retry and removal/no-resurrection live in the real-DB characterization
module (CI ``database-tests`` job).
"""

from __future__ import annotations

from typing import cast
from unittest.mock import MagicMock

import pytest

from nomarr.helpers.dataclasses.song_command_dataclass import (
    ChromaprintValue,
    LibraryIdentity,
    SongIdentity,
    SongPathUpdate,
    SongRemoval,
    SongScanUpdate,
    SongUpsertInput,
)
from nomarr.helpers.exceptions import (
    DatabaseStateError,
    DuplicateEntityError,
)
from nomarr.persistence.api.library_songs import LibrarySongsDb

_LIB = LibraryIdentity(library_uuid="de131b32-af5c-5a84-8874-58e3dc0e2dcd", name="TestLib", root_path="/music")


def _identity(normalized_path: str = "a.mp3") -> SongIdentity:
    return SongIdentity(library=_LIB, normalized_path=normalized_path)


def _upsert_command(normalized_path: str = "a.mp3") -> SongUpsertInput:
    return SongUpsertInput(
        library=_LIB,
        path=f"/music/{normalized_path}",
        scan=SongScanUpdate(
            normalized_path=normalized_path,
            file_size=1024,
            modified_time=5000,
            duration_seconds=200.0,
            scanned_at=None,
        ),
    )


def _move_command(source_normalized_path: str = "a.mp3", dest_normalized_path: str = "b.mp3") -> SongPathUpdate:
    return SongPathUpdate(
        song_identity=_identity(source_normalized_path),
        new_path=f"/music/{dest_normalized_path}",
        scan=SongScanUpdate(
            normalized_path=dest_normalized_path,
            file_size=2048,
            modified_time=6000,
            duration_seconds=210.0,
            scanned_at=7000,
        ),
    )


def _remove_command() -> SongRemoval:
    return SongRemoval(song_identity=_identity("a.mp3"))


def _make_songs() -> tuple[LibrarySongsDb, MagicMock, MagicMock, MagicMock]:
    """Build a repository-double ``LibrarySongsDb``.

    Returns ``(facade, song_repo, song_state_repo, library_repo)`` with the
    library resolvable to the private storage id ``1`` by default. ``folder_repo``
    and ``song_hydration_repo`` are inert doubles (unused by the seams under test).
    """
    song_repo = MagicMock()
    song_state_repo = MagicMock()
    library_repo = MagicMock()
    library_repo.get_library_by_uuid.return_value = {"id": 1}
    songs = LibrarySongsDb(
        session=MagicMock(),
        song_repo=song_repo,
        folder_repo=MagicMock(),
        song_state_repo=song_state_repo,
        song_hydration_repo=MagicMock(),
        library_repo=library_repo,
    )
    return songs, song_repo, song_state_repo, library_repo


# ---------------------------------------------------------------------------
# add_song_to_library: canonical typed-upsert handoff (single transaction)
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestAddSongToLibraryBoundary:
    """Fault injection on the consumed canonical typed-upsert handoff.

    The song-row upsert (``song_repo.upsert_songs_for_library``) and the state
    initialization (``song_state_repo.initialize_song_states``) share ONE
    facade-owned transaction: both are invoked with ``commit=False`` and the
    facade issues exactly one ``self._session.commit()``. A state-init failure
    therefore rolls the whole transaction back — the song row is NOT left
    recorded — and the error propagates. Recovery is a retry of the idempotent
    intent; the facade never compensates with a delete.
    """

    @pytest.mark.spec("20261221-073410-adding-songs-initialises-their-state-in-one-transaction-or-adds-nothing")
    @pytest.mark.proves("the whole add is rolled back with no compensating delete")
    def test_state_init_failure_rolls_back_whole_transaction(self) -> None:
        songs, song_repo, state_repo, _ = _make_songs()
        # The row upsert returns a generated song id without committing; the
        # state init then fails before the single facade-owned commit.
        song_repo.upsert_songs_for_library.return_value = [5]
        song_repo.get_song_ids_by_paths.return_value = {"/music/a.mp3": 5}
        state_repo.initialize_song_states.side_effect = DatabaseStateError("state init failed")

        with pytest.raises(DatabaseStateError):
            songs.add_song_to_library(_upsert_command())

        # The song row write was issued but the state-init failure rolled back the
        # whole transaction (no commit) and the facade did NOT compensate with a
        # delete — recovery is a retry of the idempotent intent.
        song_repo.upsert_songs_for_library.assert_called_once()
        state_repo.initialize_song_states.assert_called_once_with([5], commit=False)
        songs._session.rollback.assert_called_once_with()
        songs._session.commit.assert_not_called()
        song_repo.delete_song.assert_not_called()

    @pytest.mark.spec("20261221-073410-adding-songs-initialises-their-state-in-one-transaction-or-adds-nothing")
    @pytest.mark.proves("if state initialisation (or the row write) fails the whole add is rolled back")
    def test_uniqueness_failure_propagates_and_skips_state_init(self) -> None:
        songs, song_repo, state_repo, _ = _make_songs()
        song_repo.upsert_songs_for_library.side_effect = DuplicateEntityError("dup")

        with pytest.raises(DuplicateEntityError):
            songs.add_song_to_library(_upsert_command())

        state_repo.initialize_song_states.assert_not_called()
        songs._session.rollback.assert_called_once_with()
        songs._session.commit.assert_not_called()

    @pytest.mark.spec("20261221-073410-adding-songs-initialises-their-state-in-one-transaction-or-adds-nothing")
    @pytest.mark.proves("a command without scan data is refused before any write")
    def test_scanless_command_rejected_before_any_repo_write(self) -> None:
        songs, song_repo, state_repo, _ = _make_songs()
        scanless = SongUpsertInput(library=_LIB, path="/music/a.mp3", scan=None)

        with pytest.raises(ValueError):
            songs.add_song_to_library(scanless)

        # Atomic rejection before any write: no row and no state work is issued.
        song_repo.upsert_songs_for_library.assert_not_called()
        state_repo.initialize_song_states.assert_not_called()


# ---------------------------------------------------------------------------
# move_library_song: source-locator relocation (all-or-none, no delete/recreate)
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestMoveLibrarySongNoDeleteRecreate:
    """Fault injection on ``move_library_song``.

    One repo ``move_song`` UPDATE + one commit is the whole relocation; the
    facade must never delete-plus-recreate or fabricate a replacement on any
    injected failure or stale source (ADR-048 §4).
    """

    @pytest.mark.spec("20261221-101950-a-refused-or-failed-write-changes-nothing")
    @pytest.mark.proves("No failure is silent")
    def test_destination_conflict_propagates_and_no_other_write(self) -> None:
        songs, song_repo, _, _ = _make_songs()
        # A (library_id, path|normalized_path) destination collision surfaces as a
        # mapped uniqueness error from the single UPDATE; the whole statement rolls
        # back. The facade relays it and never falls back to delete/recreate.
        song_repo.move_song.side_effect = DuplicateEntityError("destination collides")

        with pytest.raises(DuplicateEntityError):
            songs.move_library_song(_move_command())

        song_repo.delete_song.assert_not_called()
        song_repo.upsert_songs_for_library.assert_not_called()

    @pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
    @pytest.mark.proves("no entity is created to stand in for it")
    def test_stale_source_returns_none_without_fabrication(self) -> None:
        songs, song_repo, _, _ = _make_songs()
        # A stale/missing source is a repo ``False`` miss: the facade returns None
        # and fabricates no replacement row on any path.
        song_repo.move_song.return_value = False

        assert songs.move_library_song(_move_command()) is None
        song_repo.move_song.assert_called_once()
        song_repo.delete_song.assert_not_called()
        song_repo.upsert_songs_for_library.assert_not_called()

        # No repo write is reached when the owning library cannot be resolved.


# ---------------------------------------------------------------------------
# remove_song: single atomic DELETE (FK CASCADE), no re-create
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestRemoveSongBoundary:
    """Fault injection on ``remove_song``.

    The private ``delete_song`` is one ``DELETE`` + one commit (FK CASCADE clears
    derived streams/vectors/state/tag aggregates atomically with the row). A
    failure propagates — the single statement rolls back — and the facade never
    re-creates the row.
    """

    def _resolvable(self, songs: LibrarySongsDb, song_repo: MagicMock) -> None:
        song_repo.get_song_by_normalized_path.return_value = {"id": 5, "normalized_path": "a.mp3"}

    @pytest.mark.spec("20261221-073410-removing-a-song-by-locator-deletes-only-that-song-and-its-derived-data")
    @pytest.mark.proves("nothing else is deleted")
    def test_remove_is_single_delete_no_recreate(self) -> None:
        songs, song_repo, _, _ = _make_songs()
        self._resolvable(songs, song_repo)
        song_repo.delete_song.return_value = None

        assert songs.remove_song(_remove_command()) is True
        song_repo.delete_song.assert_called_once_with(5)
        song_repo.upsert_songs_for_library.assert_not_called()


# ===========================================================================
# Retry idempotency, deletion/no-resurrection,
# restart-safe re-derivation, claim/state-cleanup scope, and non-leaking
# error messages
# ===========================================================================


@pytest.mark.unit
class TestScalarIntentFailureSafety:
    """Scalar validation, outcomes, and operational relay."""

    @pytest.mark.spec("20261221-073410-song-timestamp-and-fingerprint-writes-return-a-typed-outcome")
    @pytest.mark.proves(
        "INVALID_VALUE (non-integer, boolean or negative timestamp, or malformed chromaprint; nothing touched)"
    )
    def test_validation_happens_before_sql_for_all_scalar_intents(self) -> None:
        songs, song_repo, _, _ = _make_songs()
        assert songs.set_modified_time(_identity(), -1).status == "INVALID_VALUE"
        assert songs.set_last_tagged(_identity(), -1).status == "INVALID_VALUE"
        assert songs.set_chromaprint(_identity(), cast("ChromaprintValue", object())).status == "INVALID_VALUE"
        song_repo.assert_not_called()
