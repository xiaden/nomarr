# mypy: disable-error-code=func-returns-value
"""Unit tests for ``LibraryDb`` delegation to the four sub-facades.

These tests cover the sealed domain contracts (per ADR-032/041/043):

- Library-facing methods accept/return ``Library`` / ``LibraryUpdate`` /
  ``LibraryPipelineState`` / ``LibraryFolder`` / ``LibraryScan`` domain values;
  storage ``id``/``library_id``/row shapes never cross the facade.
- Tag-facing methods accept/return ``TagRef`` / ``SongTagAssignment`` /
  ``TagUsage`` / ``RelinkResult`` / ``TagCleanupResult``; song identity is the
  natural ``SongIdentity`` (never a PostgreSQL ``song_id``).
- Library identity conversion remains a persistence-internal library-handle
  operation; song identity crosses the facade only as ``SongIdentity``.
"""

from __future__ import annotations

from unittest.mock import MagicMock, call

import pytest

from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import (
    LibraryIdentity,
    SongIdentity,
    SongPathUpdate,
    SongRemoval,
    SongScanUpdate,
    SongUpsertInput,
)
from nomarr.helpers.dataclasses.song_dataclass import Song
from nomarr.helpers.dataclasses.song_state_candidate_dataclass import SongStateCandidate
from nomarr.helpers.dataclasses.song_tag_dataclass import (
    TagRef,
)
from nomarr.persistence.api.library import LibraryDb
from nomarr.persistence.api.library_regions import LibraryRegionsDb
from nomarr.persistence.api.library_scans import LibraryScansDb
from nomarr.persistence.api.library_songs import LibrarySongsDb
from nomarr.persistence.api.library_tags import LibraryTagsDb

# ── helpers ───────────────────────────────────────────────────────────────


_SONG_ROW: dict = {
    "id": 10,
    "library_id": 1,
    "folder_id": None,
    "path": "/music/a.mp3",
    "normalized_path": "a.mp3",
    "file_size": 100,
    "modified_time": 1000,
    "duration_seconds": 120.5,
    "chromaprint": None,
    "needs_tagging": 1,
    "tagged": 1,
    "calibration_hash": None,
    "write_claimed_by": None,
    "last_tagged_at": None,
    "scanned_at": 1000,
    "created_at": 1000,
}

_LIBRARY_ROW: dict = {
    "id": 1,
    "library_uuid": "de131b32-af5c-5a84-8874-58e3dc0e2dcd",
    "name": "TestLib",
    "path": "/music",
    "library_type": "music",
    "watch_mode": "off",
    "file_write_mode": "full",
    "auto_curate": 0,
    "created_at": 1,
    "updated_at": 1,
}


def _song_row() -> dict:
    return dict(_SONG_ROW)


def _library_row() -> dict:
    return dict(_LIBRARY_ROW)


def _make_library_db() -> tuple[
    LibraryDb,
    MagicMock,
    MagicMock,
    MagicMock,
    MagicMock,
    MagicMock,
    MagicMock,
    MagicMock,
    MagicMock,
]:
    library_repo = MagicMock()
    song_repo = MagicMock()
    folder_repo = MagicMock()
    scan_repo = MagicMock()
    tag_repo = MagicMock()
    song_tag_repo = MagicMock()
    song_state_repo = MagicMock()
    pipeline_repo = MagicMock()
    # Default natural-key resolution for the canonical _LIB: library -> id 1.
    library_repo.get_library_by_natural_key.return_value = {"id": 1}
    library_repo.get_library_by_uuid.return_value = {"id": 1, "library_uuid": "de131b32-af5c-5a84-8874-58e3dc0e2dcd"}
    library_repo.get_library_ids_by_uuids.return_value = {"de131b32-af5c-5a84-8874-58e3dc0e2dcd": 1}
    songs = LibrarySongsDb(
        session=MagicMock(),
        song_repo=song_repo,
        folder_repo=folder_repo,
        song_state_repo=song_state_repo,
        song_hydration_repo=MagicMock(),
        library_repo=library_repo,
    )
    tags = LibraryTagsDb(
        session=MagicMock(),
        tag_repo=tag_repo,
        song_tag_repo=song_tag_repo,
        song_repo=song_repo,
        library_repo=library_repo,
        song_state_repo=MagicMock(),
    )
    scans = LibraryScansDb(session=MagicMock(), scan_repo=scan_repo, library_repo=library_repo)
    regions = LibraryRegionsDb(
        session=MagicMock(),
        library_repo=library_repo,
        song_state_repo=song_state_repo,
        pipeline_repo=pipeline_repo,
    )
    db = LibraryDb(
        session=MagicMock(),
        songs=songs,
        tags=tags,
        scans=scans,
        regions=regions,
        library_reset_repo=MagicMock(),
    )
    return (
        db,
        library_repo,
        song_repo,
        folder_repo,
        scan_repo,
        tag_repo,
        song_tag_repo,
        song_state_repo,
        pipeline_repo,
    )


_TEST_LIBRARY = LibraryIdentity(library_uuid="de131b32-af5c-5a84-8874-58e3dc0e2dcd", name="TestLib", root_path="/music")
_LIB = Library(library_uuid="de131b32-af5c-5a84-8874-58e3dc0e2dcd", name="TestLib", root_path="/music")


def _song(normalized_path: str = "a.mp3") -> SongIdentity:
    return SongIdentity(library=_TEST_LIBRARY, normalized_path=normalized_path)


# ── Library CRUD ──────────────────────────────────────────────────────────


@pytest.mark.spec("20261221-061020-every-library-has-a-unique-immutable-uuid-that-application-locators-use-")
@pytest.mark.unit
@pytest.mark.proves("A library is resolved by its UUID even when the name or path it was given is stale")
def test_stale_library_value_resolves_after_rename() -> None:
    """A Library captured before a rename still addresses its row (issues #165, #193)."""
    db, library_repo, *_ = _make_library_db()
    library_repo.get_library_by_uuid = MagicMock(return_value={"id": 1})
    library_repo.get_library_by_natural_key = MagicMock(return_value=None)
    library_repo.get_library = MagicMock(return_value=_library_row())
    stale = Library(library_uuid=_LIB.library_uuid, name="Old Name", root_path="/old")

    result = db.get_library(stale)

    # The uuid decides; the stale name/path never reach the lookup, and the
    # caller gets the row's current values back.
    assert result is not None
    assert result.library_uuid == _LIB.library_uuid
    assert result.name == "TestLib"
    assert result.root_path == "/music"
    library_repo.get_library_by_natural_key.assert_not_called()


@pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
@pytest.mark.unit
@pytest.mark.proves("it is refused or returns nothing")
def test_get_library_returns_none_when_missing() -> None:
    db, library_repo, *_ = _make_library_db()
    library_repo.get_library_by_uuid = MagicMock(return_value=None)

    result = db.get_library(_LIB)

    assert result is None
    library_repo.get_library.assert_not_called()


@pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
@pytest.mark.unit
@pytest.mark.proves("It changes nothing, no entity is created to stand in for it")
def test_remove_library_returns_false_when_not_found() -> None:
    db, library_repo, *_ = _make_library_db()
    library_repo.get_library_by_uuid = MagicMock(return_value=None)

    result = db.remove_library(_LIB)

    assert result is False
    library_repo.remove_library.assert_not_called()


# ── Song read operations ──────────────────────────────────────────────────


@pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
@pytest.mark.spec("20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden")
@pytest.mark.unit
@pytest.mark.proves("Nothing outside persistence sees rows, ids, columns, sessions, transactions or SQL")
def test_get_song_by_locator_delegates() -> None:
    db, library_repo, song_repo, *_ = _make_library_db()
    song_repo.get_song_by_normalized_path = MagicMock(return_value=_song_row())

    result = db.get_song(_song())

    assert isinstance(result, Song)
    assert not hasattr(result, "song_id")  # generated songs.id stays persistence-private
    assert result.path == "/music/a.mp3"
    library_repo.get_library_by_uuid.assert_called_once_with("de131b32-af5c-5a84-8874-58e3dc0e2dcd")
    song_repo.get_song_by_normalized_path.assert_called_once_with(1, "a.mp3")


@pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
@pytest.mark.unit
@pytest.mark.proves("it is refused or returns nothing")
def test_get_song_by_locator_missing_song_is_none() -> None:
    db, _, song_repo, *_ = _make_library_db()
    song_repo.get_song_by_normalized_path = MagicMock(return_value=None)

    assert db.get_song(_song()) is None


@pytest.mark.spec("20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden")
@pytest.mark.unit
@pytest.mark.proves("Nothing outside persistence sees rows, ids, columns, sessions, transactions or SQL")
def test_get_song_by_path_delegates_with_library_scope() -> None:
    db, library_repo, song_repo, *_ = _make_library_db()
    song_repo.get_song_by_path = MagicMock(return_value=_song_row())

    result = db.get_song_by_path("/music/song.mp3", _LIB)

    assert isinstance(result, Song)
    assert not hasattr(result, "song_id")  # generated songs.id stays persistence-private
    library_repo.get_library_by_uuid.assert_called_once_with("de131b32-af5c-5a84-8874-58e3dc0e2dcd")
    song_repo.get_song_by_path.assert_called_once_with("/music/song.mp3", 1)


@pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
@pytest.mark.unit
@pytest.mark.proves("it is refused or returns nothing")
def test_get_song_by_normalized_path_missing_library_is_none() -> None:
    db, library_repo, song_repo, *_ = _make_library_db()
    library_repo.get_library_by_uuid = MagicMock(return_value=None)
    song_repo.get_song_by_normalized_path = MagicMock()

    assert db.get_song_by_normalized_path(_TEST_LIBRARY, "a.mp3") is None
    song_repo.get_song_by_normalized_path.assert_not_called()


@pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
@pytest.mark.unit
@pytest.mark.proves("it is refused or returns nothing")
def test_list_songs_by_identity_omits_missing_library_and_song() -> None:
    db, library_repo, song_repo, *_ = _make_library_db()
    # Library natural keys resolve only for TestLib; the "ghost" library is
    # unresolvable and omitted. Only a.mp3 exists as a song row.
    library_repo.get_library_ids_by_uuids = MagicMock(return_value={"de131b32-af5c-5a84-8874-58e3dc0e2dcd": 1})
    song_repo.get_song_ids_by_normalized_paths = MagicMock(return_value={(1, "a.mp3"): 10})
    row_a = _song_row()
    song_repo.get_songs_by_ids = MagicMock(return_value=[row_a])
    ghost = SongIdentity(
        library=LibraryIdentity(library_uuid="7c44ca4f-53b3-5fbc-8297-59907f30eede", name="Ghost", root_path="/ghost"),
        normalized_path="c.mp3",
    )

    result = db.list_songs_by_identity([_song("a.mp3"), ghost, _song("missing.mp3")])

    assert [r.path for r in result] == ["/music/a.mp3"]
    # Both TestLib locators are resolved as targets (missing.mp3 just has no
    # row); the unresolvable Ghost library is never queried.
    song_repo.get_song_ids_by_normalized_paths.assert_called_once_with([(1, "a.mp3"), (1, "missing.mp3")])


@pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
@pytest.mark.unit
@pytest.mark.proves("it is refused or returns nothing")
def test_list_songs_unknown_library_raises() -> None:
    db, library_repo, song_repo, *_ = _make_library_db()
    library_repo.get_library_by_uuid = MagicMock(return_value=None)
    song_repo.list_songs = MagicMock()

    with pytest.raises(LookupError):
        db.list_songs(_TEST_LIBRARY)
    song_repo.list_songs.assert_not_called()


# ── Song mutations ────────────────────────────────────────────────────────


@pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
@pytest.mark.spec("20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden")
@pytest.mark.unit
@pytest.mark.proves("Nothing outside persistence sees rows, ids, columns, sessions, transactions or SQL")
def test_add_song_to_library_delegates_typed_command() -> None:
    db, library_repo, song_repo, *_ = _make_library_db()
    song_repo.list_existing_song_paths = MagicMock(return_value=[])
    song_repo.upsert_songs_for_library = MagicMock(return_value=[42])
    song_repo.get_song_ids_by_paths = MagicMock(return_value={"/music/a.mp3": 42})
    scan = SongScanUpdate(
        normalized_path="a.mp3",
        file_size=100,
        modified_time=1000,
        duration_seconds=120.5,
        scanned_at=1000,
    )
    command = SongUpsertInput(
        library=_TEST_LIBRARY,
        path="/music/a.mp3",
        scan=scan,
        last_tagged_at=2000,
    )

    result = db.add_song_to_library(command)

    # The facade returns the natural SongIdentity, never the generated song id.
    assert isinstance(result, SongIdentity)
    assert result == SongIdentity(library=_TEST_LIBRARY, normalized_path="a.mp3")
    assert not isinstance(result, int)
    library_repo.get_library_by_uuid.assert_called_once_with("de131b32-af5c-5a84-8874-58e3dc0e2dcd")
    song_repo.upsert_songs_for_library.assert_called_once_with(
        1,
        [
            {
                "path": "/music/a.mp3",
                "normalized_path": "a.mp3",
                "file_size": 100,
                "modified_time": 1000,
                "duration_seconds": 120.5,
                "scanned_at": 1000,
                "chromaprint": None,
                "last_tagged_at": 2000,
            }
        ],
        commit=False,
    )


@pytest.mark.spec("20261221-073410-adding-songs-initialises-their-state-in-one-transaction-or-adds-nothing")
@pytest.mark.unit
@pytest.mark.proves(
    "writes the song rows and initialises the processing state of only the genuinely new songs in one transaction"
)
def test_add_song_to_library_initializes_states_with_private_id() -> None:
    db, _, song_repo, _, _, _, _, song_state_repo, _ = _make_library_db()
    song_repo.list_existing_song_paths = MagicMock(return_value=[])
    song_repo.upsert_songs_for_library = MagicMock(return_value=[42])
    song_repo.get_song_ids_by_paths = MagicMock(return_value={"/music/a.mp3": 42})
    scan = SongScanUpdate(
        normalized_path="a.mp3",
        file_size=100,
        modified_time=1000,
    )
    command = SongUpsertInput(library=_TEST_LIBRARY, path="/music/a.mp3", scan=scan)

    result = db.add_song_to_library(command)

    assert result == SongIdentity(library=_TEST_LIBRARY, normalized_path="a.mp3")
    # State init is driven by the path-resolved private song id and stays internal.
    song_state_repo.initialize_song_states.assert_called_once_with([42], commit=False)


@pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
@pytest.mark.unit
@pytest.mark.proves("no entity is created to stand in for it")
def test_add_song_to_library_missing_library_raises_lookup_error() -> None:
    db, library_repo, song_repo, *_ = _make_library_db()
    library_repo.get_library_by_uuid = MagicMock(return_value=None)
    command = SongUpsertInput(library=_TEST_LIBRARY, path="/music/a.mp3")

    with pytest.raises(LookupError, match="does not exist"):
        db.add_song_to_library(command)
    song_repo.upsert_songs_for_library.assert_not_called()


# ── insert / update / recovery / negative (P4 invariants) ──────────────────


@pytest.mark.spec("20261221-061020-rescanning-a-library-never-resets-the-processing-state-of-songs-it-alrea")
@pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
@pytest.mark.unit
@pytest.mark.proves(
    "Only new songs get their initial processing state; existing songs keep their ML and calibration state"
)
def test_add_song_to_library_same_natural_path_inserts_then_updates() -> None:
    """Re-upserting the same natural path + library updates the one row in place.

    The facade forwards a stable unique ``(library_id, path)`` key (identical
    ``path``/``normalized_path`` on both calls) so the repository's unique
    ``uq_songs_library_path`` conflict upsert updates rather than duplicates, and
    it refreshes the scan metadata on the update. A stateful repository double
    emulates that unique-on-path behaviour to prove the facade presents the same
    key and refreshable scan columns across insert and update. The repository
    remains the owner of the actual one-row/no-duplicate DB guarantee (pinned by
    ``test_song_repo.py::test_upsert_song_insert`` / ``test_upsert_song_update``).
    """
    db, _, song_repo, _, _, _, _, song_state_repo, _ = _make_library_db()

    # In-memory rows keyed by the natural physical path; an id is assigned on
    # first insert and kept on a same-path update (mirrors on_conflict semantics).
    rows: dict[str, dict[str, object]] = {}

    def _upsert_tracking(library_id: int, payloads: list[dict[str, object]], *, commit: bool = True) -> list[int]:
        ids: list[int] = []
        for payload in payloads:
            path = str(payload["path"])
            if path in rows:
                rows[path].update({k: v for k, v in payload.items() if k != "path"})
            else:
                rows[path] = {**payload, "id": len(rows) + 1}
            ids.append(int(rows[path]["id"]))  # type: ignore[arg-type]
        return ids

    song_repo.upsert_songs_for_library = MagicMock(side_effect=_upsert_tracking)
    song_repo.list_existing_song_paths = MagicMock(
        side_effect=lambda _library_id, paths: [p for p in paths if p in rows]
    )
    song_repo.get_song_ids_by_paths = MagicMock(
        side_effect=lambda _library_id, paths: {p: int(rows[p]["id"]) for p in paths}  # type: ignore[arg-type]
    )

    def _command(file_size: int, modified_time: int) -> SongUpsertInput:
        scan = SongScanUpdate(
            normalized_path="a.mp3",
            file_size=file_size,
            modified_time=modified_time,
            duration_seconds=120.5,
        )
        return SongUpsertInput(library=_TEST_LIBRARY, path="/music/a.mp3", scan=scan)

    first = db.add_song_to_library(_command(file_size=100, modified_time=1000))
    assert first == SongIdentity(library=_TEST_LIBRARY, normalized_path="a.mp3")
    assert isinstance(first, SongIdentity)
    assert not isinstance(first, int)

    second = db.add_song_to_library(_command(file_size=200, modified_time=2000))

    assert len(rows) == 1  # no duplicate row under the stable natural key
    stored = rows["/music/a.mp3"]
    assert stored["file_size"] == 200
    assert stored["modified_time"] == 2000
    assert second == first  # same natural identity, same underlying storage row

    calls = song_repo.upsert_songs_for_library.call_args_list
    assert len(calls) == 2
    assert calls[0].args[1][0]["path"] == calls[1].args[1][0]["path"]
    assert calls[0].args[1][0]["normalized_path"] == calls[1].args[1][0]["normalized_path"]
    # Create-only initialization: the first upsert inserts and initializes,
    # the same-path re-upsert preserves the existing states (no re-init).
    assert song_state_repo.initialize_song_states.call_count == 1


@pytest.mark.spec("20261221-101950-a-refused-or-failed-write-changes-nothing")
@pytest.mark.unit
@pytest.mark.proves("A request refused for bad input changes nothing")
def test_add_song_to_library_rejects_scanless_command() -> None:
    """A scan-less ``SongUpsertInput`` cannot satisfy the songs row contract.

    ``file_size``/``modified_time`` are non-null columns sourced only from scan
    (no DB default, no other source), so the private mapper rejects a command
    with ``scan=None`` before any half-built payload reaches the repository.
    Scan-less commands were never a supported legacy upsert path, so no prior
    error behaviour is displaced.
    """
    db, _, song_repo, *_ = _make_library_db()
    command = SongUpsertInput(library=_TEST_LIBRARY, path="/music/a.mp3")

    with pytest.raises(ValueError, match="requires scan metadata"):
        db.add_song_to_library(command)
    song_repo.upsert_songs_for_library.assert_not_called()


@pytest.mark.spec("20261221-073410-adding-songs-initialises-their-state-in-one-transaction-or-adds-nothing")
@pytest.mark.unit
@pytest.mark.proves("repeating the same idempotent add succeeds")
def test_add_song_to_library_retry_after_state_init_failure_succeeds() -> None:
    """Recovery is the existing caller retry: re-invoking the idempotent intent
    after a state-init failure succeeds.

    The repository upsert and the state initializer share one facade-owned
    transaction (``commit=False``), so a state-init failure rolls the row back
    and the caller's supported recovery is a retry that re-runs both; the row
    is still treated as new on the retry. No restart protocol is invented here.
    """
    db, _, song_repo, _, _, _, _, song_state_repo, _ = _make_library_db()
    song_repo.list_existing_song_paths = MagicMock(return_value=[])
    song_repo.upsert_songs_for_library = MagicMock(return_value=[42])
    song_repo.get_song_ids_by_paths = MagicMock(return_value={"/music/a.mp3": 42})
    song_state_repo.initialize_song_states = MagicMock(side_effect=[RuntimeError("state init failed"), None])
    scan = SongScanUpdate(normalized_path="a.mp3", file_size=100, modified_time=1000)
    command = SongUpsertInput(library=_TEST_LIBRARY, path="/music/a.mp3", scan=scan)

    with pytest.raises(RuntimeError, match="state init failed"):
        db.add_song_to_library(command)

    result = db.add_song_to_library(command)
    assert result == SongIdentity(library=_TEST_LIBRARY, normalized_path="a.mp3")
    assert song_repo.upsert_songs_for_library.call_count == 2
    assert song_state_repo.initialize_song_states.call_count == 2


@pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
@pytest.mark.unit
@pytest.mark.proves("It changes nothing, no entity is created to stand in for it")
def test_remove_song_missing_is_false() -> None:
    # A removal whose locator no longer resolves returns a deterministic
    # ``False`` (ADR-048) — not an error, not an integer fallback.
    db, _, song_repo, *_ = _make_library_db()
    song_repo.get_song_by_normalized_path = MagicMock(return_value=None)
    song_repo.delete_song = MagicMock()

    assert db.remove_song(SongRemoval(song_identity=_song())) is False
    song_repo.delete_song.assert_not_called()


@pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
@pytest.mark.unit
@pytest.mark.proves("It changes nothing, no entity is created to stand in for it")
def test_remove_song_missing_library_is_false() -> None:
    db, library_repo, song_repo, *_ = _make_library_db()
    library_repo.get_library_by_uuid = MagicMock(return_value=None)
    song_repo.delete_song = MagicMock()

    assert db.remove_song(SongRemoval(song_identity=_song())) is False
    song_repo.delete_song.assert_not_called()


@pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
@pytest.mark.unit
@pytest.mark.proves("It changes nothing, no entity is created to stand in for it")
def test_remove_song_by_path_returns_silently_when_not_found() -> None:
    db, _, song_repo, *_ = _make_library_db()
    song_repo.get_song_by_path = MagicMock(return_value=None)
    song_repo.delete_song = MagicMock()

    db.remove_song_by_path("/nonexistent.mp3", _LIB)

    song_repo.delete_song.assert_not_called()


# ── Tag operations (domain contract) ──────────────────────────────────────


@pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
@pytest.mark.spec("20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s")
@pytest.mark.unit
@pytest.mark.proves("neither boundary exposes persistence identifiers or row-shaped objects as domain tags")
def test_domain_tag_identities_hide_storage_ids() -> None:
    """TagRef/TagUsage returned by the facade carry no storage primary keys (ADR-032/041)."""
    db, _, _, _, _, tag_repo, *_ = _make_library_db()
    tag_repo.list_tags = MagicMock(return_value=[{"id": 7, "name": "artist", "value": "X", "namespace": ""}])

    result = db.list_tags()

    assert isinstance(result[0], TagRef)
    assert not hasattr(result[0], "id")
    assert not hasattr(result[0], "tag_id")
    assert result[0].namespace == "default"


@pytest.mark.spec("20261221-073411-a-batch-tag-read-returns-one-entry-per-requested-resolvable-song")
@pytest.mark.unit
@pytest.mark.proves("an empty tuple for a song with no tags")
def test_list_song_tags_for_songs_empty_batch_groups_all() -> None:
    db, _, _, _, _, _, song_tag_repo, *_ = _make_library_db()
    song_repo_handle = db._songs._song_repo
    song_repo_handle.get_song_ids_by_normalized_paths = MagicMock(return_value={(1, "a.mp3"): 1, (1, "b.mp3"): 2})
    song_tag_repo.get_tags_for_songs_batch = MagicMock(return_value=[])

    result = db.list_song_tags_for_songs([_song(), _song("b.mp3")])

    assert result == {_song(): (), _song("b.mp3"): ()}


# ── Scan operations (LibraryScan domain) ──────────────────────────────────


@pytest.mark.spec("20261221-061019-library-scans-enforce-one-active-scan-and-typed-scan-state")
@pytest.mark.unit
@pytest.mark.proves("for a scan that is no longer the library's current one, raises")
def test_record_scan_progress_raises_when_scan_is_no_longer_current() -> None:
    """A stale progress write must raise instead of silently no-op."""
    db, _, _, _, scan_repo, *_ = _make_library_db()
    scan_repo.update_latest_scan_by_library_key = MagicMock(return_value=False)
    scan_repo.get_scan_record = MagicMock(return_value={"id": 42, "scan_type": "quick"})

    with pytest.raises(
        ValueError,
        match=r"no longer current|no longer the current scan",
    ):
        db.record_scan_progress(_LIB, heartbeat_at=123, progress=5)


@pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
@pytest.mark.unit
@pytest.mark.proves("It changes nothing, no entity is created to stand in for it")
def test_remove_scan_noop_when_not_exists() -> None:
    db, _, _, _, scan_repo, *_ = _make_library_db()
    scan_repo.get_scan_record = MagicMock(return_value=None)
    scan_repo.delete_scan_record = MagicMock()

    db.remove_scan(_LIB)

    scan_repo.delete_scan_record.assert_not_called()


# ── Sub-facade maintenance surfaces ───────────────────────────────────────


def _make_songs_db() -> tuple[LibrarySongsDb, MagicMock, MagicMock]:
    song_repo = MagicMock()
    folder_repo = MagicMock()
    song_state_repo = MagicMock()
    db = LibrarySongsDb(
        session=MagicMock(),
        song_repo=song_repo,
        folder_repo=folder_repo,
        song_state_repo=song_state_repo,
        song_hydration_repo=MagicMock(),
        library_repo=MagicMock(),
    )
    return db, song_repo, folder_repo


@pytest.mark.spec("20261221-073411-pruning-orphaned-songs-deletes-songs-without-an-owning-library-and-retur")
@pytest.mark.unit
@pytest.mark.proves("deletes every song row with no owning library")
def test_maintenance_prune_orphaned_songs_returns_count_only() -> None:
    """``prune_orphaned_songs`` is locator-free and returns only an int count.

    Persistence resolves the orphan row handles privately and never exposes a
    generated ``songs.id``, row, or handle to the caller.
    """
    db, song_repo, _ = _make_songs_db()
    song_repo.list_orphaned_song_ids = MagicMock(return_value=[7, 9])

    result = db.prune_orphaned_songs()

    assert result == 2
    assert isinstance(result, int)
    assert not hasattr(result, "song")
    song_repo.list_orphaned_song_ids.assert_called_once_with()
    assert song_repo.delete_song.call_args_list == [call(7), call(9)]


@pytest.mark.spec("20261221-073411-pruning-orphaned-songs-deletes-songs-without-an-owning-library-and-retur")
@pytest.mark.unit
@pytest.mark.proves("returns only the number removed, 0 when none")
def test_maintenance_prune_orphaned_songs_empty_returns_zero() -> None:
    db, song_repo, _ = _make_songs_db()
    song_repo.list_orphaned_song_ids = MagicMock(return_value=[])

    result = db.prune_orphaned_songs()

    assert result == 0
    song_repo.delete_song.assert_not_called()


@pytest.mark.unit
class TestMoveLibrarySong:
    """Atomic Song-move intent delegation and contract (ADR-048).

    ``db.move_library_song(command)`` (LibraryDb) forwards one typed
    ``SongPathUpdate`` to the LibrarySongsDb intent, which resolves the source
    locator's natural library privately and maps it onto exactly one
    ``SongRepository.move_song(library_id, source_normalized_path, payload)``
    call — the transaction owner. The facade neither opens a transaction, nor
    inserts/deletes/recreates a row, so associations stay attached. A stale/
    missing source locator is a ``None`` miss (superseding the historical
    ``LookupError``); the destination ``SongIdentity`` is returned on success.
    """

    @staticmethod
    def _source(normalized_path: str = "a.mp3") -> SongIdentity:
        return SongIdentity(library=_TEST_LIBRARY, normalized_path=normalized_path)

    @staticmethod
    def _command(source_identity: SongIdentity | None = None, **scan_overrides: object) -> SongPathUpdate:
        scan_defaults: dict = {
            "normalized_path": "sub/b.mp3",
            "file_size": 4321,
            "modified_time": 8765,
            "duration_seconds": 223.5,
            "scanned_at": 5555,
        }
        scan_defaults.update(scan_overrides)
        return SongPathUpdate(
            song_identity=source_identity if source_identity is not None else TestMoveLibrarySong._source("a.mp3"),
            new_path="/music/b.mp3",
            scan=SongScanUpdate(**scan_defaults),  # type: ignore[arg-type]
        )

    @pytest.mark.spec("20261221-101950-a-refused-or-failed-write-changes-nothing")
    @pytest.mark.proves("A request refused for bad input changes nothing")
    def test_none_normalized_path_rejected_before_any_write(self) -> None:
        db, _, song_repo, *_ = _make_library_db()

        with pytest.raises(ValueError, match="normalized_path"):
            db._songs.move_library_song(self._command(normalized_path=None))

        song_repo.move_song.assert_not_called()

    @pytest.mark.spec("20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden")
    @pytest.mark.proves("One user intent is one persistence call that completes or fails as a whole")
    def test_no_two_call_surface_and_no_session_mechanics_exposed(self) -> None:
        """The retired path + scan-metadata two-call choreography is gone and the
        facade exposes no transaction/begin/commit surface (AR-SDR-4)."""
        db, *_ = _make_library_db()
        for facade in (db, db._songs):
            assert not hasattr(facade, "update_library_song_path")
            assert not hasattr(facade, "update_library_song_scan_metadata")
            for name in ("transaction", "begin", "begin_nested", "commit"):
                assert not hasattr(facade, name), f"move surface must not expose '{name}'"
        assert hasattr(db, "move_library_song")
        assert hasattr(db._songs, "move_library_song")


# ── list_songs_with_state (typed state-read owner) ───────────────────────


def _row(song_id: int = 10, normalized_path: str = "a.mp3", *, scanned_at: int = 1000) -> dict:
    row = dict(_SONG_ROW)
    row.update(id=song_id, normalized_path=normalized_path, scanned_at=scanned_at)
    return row


@pytest.mark.spec("20261221-073411-reading-the-songs-in-a-state-is-library-scoped-deterministic-and-bounded")
@pytest.mark.unit
@pytest.mark.proves("ordering is (library name, root path, normalized path)")
def test_list_songs_with_state_returns_typed_candidates() -> None:
    db, library_repo, song_repo, _, _, _, _, song_state_repo, _ = _make_library_db()
    song_state_repo.list_songs_in_state = MagicMock(return_value=[10, 11])
    song_repo.get_songs_by_ids = MagicMock(return_value=[_row(), _row(11, "b.mp3", scanned_at=2000)])
    song_state_repo.get_song_states_for_songs = MagicMock(
        return_value={10: {"processed", "hydrated"}, 11: {"processed"}}
    )
    library_repo.get_libraries_by_ids = MagicMock(return_value=[dict(_LIBRARY_ROW)])

    result = db.list_songs_with_state("processed")

    assert len(result) == 2
    # Default ordering: (library name, root_path, normalized_path).
    assert [c.identity.normalized_path for c in result] == ["a.mp3", "b.mp3"]
    a, _b = result
    assert isinstance(a, SongStateCandidate)
    assert a.identity == SongIdentity(library=_TEST_LIBRARY, normalized_path="a.mp3")
    assert a.identity.library == _TEST_LIBRARY
    assert isinstance(a.song, Song)
    assert a.song.normalized_path == "a.mp3"
    assert a.song.path == "/music/a.mp3"
    assert a.states == ("hydrated", "processed")  # sorted state names, never ids
    # No generated key / storage identity crosses the boundary.
    assert not hasattr(a.song, "song_id")
    assert not hasattr(a.song, "library_id")
    assert not hasattr(a.identity, "song_id")
    song_state_repo.list_songs_in_state.assert_called_once_with("processed")
    song_repo.get_songs_by_ids.assert_called_once_with([10, 11])
    song_state_repo.get_song_states_for_songs.assert_called_once_with([10, 11])


@pytest.mark.spec("20261221-073411-reading-the-songs-in-a-state-is-library-scoped-deterministic-and-bounded")
@pytest.mark.unit
@pytest.mark.proves("an unresolvable library gives an empty result")
def test_list_songs_with_state_unknown_library_is_empty() -> None:
    db, library_repo, song_repo, _, _, _, _, song_state_repo, _ = _make_library_db()
    song_state_repo.list_songs_in_state = MagicMock(return_value=[10])
    library_repo.get_library_by_uuid = MagicMock(return_value=None)

    result = db.list_songs_with_state("processed", library=_TEST_LIBRARY)

    assert result == []
    song_repo.get_songs_by_ids.assert_not_called()


@pytest.mark.spec("20261221-073411-reading-the-songs-in-a-state-is-library-scoped-deterministic-and-bounded")
@pytest.mark.unit
@pytest.mark.proves("duplicates are de-duplicated")
def test_list_songs_with_state_duplicate_handles_are_deterministic() -> None:
    db, library_repo, song_repo, _, _, _, _, song_state_repo, _ = _make_library_db()
    song_state_repo.list_songs_in_state = MagicMock(return_value=[11, 10, 11, 10])
    song_repo.get_songs_by_ids = MagicMock(return_value=[_row(), _row(11, "b.mp3")])
    song_state_repo.get_song_states_for_songs = MagicMock(return_value={10: {"processed"}, 11: {"processed"}})
    library_repo.get_libraries_by_ids = MagicMock(return_value=[dict(_LIBRARY_ROW)])

    result = db.list_songs_with_state("processed")

    assert [candidate.identity.normalized_path for candidate in result] == ["a.mp3", "b.mp3"]
    song_repo.get_songs_by_ids.assert_called_once_with([11, 10])


@pytest.mark.spec("20261221-073411-reading-the-songs-in-a-state-is-library-scoped-deterministic-and-bounded")
@pytest.mark.unit
@pytest.mark.proves("a song whose owning library is missing is omitted")
def test_list_songs_with_state_missing_owner_is_stale_locator_miss() -> None:
    db, library_repo, song_repo, _, _, _, _, song_state_repo, _ = _make_library_db()
    song_state_repo.list_songs_in_state = MagicMock(return_value=[10])
    song_repo.get_songs_by_ids = MagicMock(return_value=[_row()])
    song_state_repo.get_song_states_for_songs = MagicMock(return_value={10: {"processed"}})
    library_repo.get_libraries_by_ids = MagicMock(return_value=[])

    assert db.list_songs_with_state("processed") == []


@pytest.mark.spec("20261221-073411-reading-the-songs-in-a-state-is-library-scoped-deterministic-and-bounded")
@pytest.mark.unit
@pytest.mark.proves("or newest activity first with the limit applied by the database")
def test_list_songs_with_state_order_by_activity_and_limit() -> None:
    # Spec: with activity order and a limit, the database orders and cuts (only the shown
    # songs are read), and the result keeps that order.
    db, library_repo, song_repo, _, _, _, _, song_state_repo, _ = _make_library_db()
    song_state_repo.list_songs_in_state = MagicMock(side_effect=AssertionError("whole state must not be listed"))
    song_state_repo.list_song_ids_in_state_by_activity = MagicMock(return_value=[11])
    song_repo.get_songs_by_ids = MagicMock(return_value=[_row(11, "b.mp3", scanned_at=5000)])
    song_state_repo.get_song_states_for_songs = MagicMock(return_value={11: {"processed"}})
    library_repo.get_libraries_by_ids = MagicMock(return_value=[dict(_LIBRARY_ROW)])

    result = db.list_songs_with_state("processed", order_by_activity=True, limit=1)

    assert [c.identity.normalized_path for c in result] == ["b.mp3"]
    song_state_repo.list_song_ids_in_state_by_activity.assert_called_once_with("processed", limit=1, library_id=None)
    song_repo.get_songs_by_ids.assert_called_once_with([11])


# ── list_songs_with_state_among (bounded locator-scoped state read) ──────


def _domain_song(normalized_path: str) -> Song:
    return Song(
        path=f"/music/{normalized_path}",
        normalized_path=normalized_path,
        file_size=0,
        modified_time=0,
        duration_seconds=None,
        chromaprint=None,
        needs_tagging=False,
        tagged=True,
        calibration_hash=None,
        write_claimed_by=None,
        last_tagged_at=None,
        scanned_at=None,
        created_at=0,
    )


@pytest.mark.spec("20261221-073411-reading-the-songs-in-a-state-is-library-scoped-deterministic-and-bounded")
@pytest.mark.unit
@pytest.mark.proves("returns for each song a candidate with its locator, domain Song and sorted state names")
def test_list_songs_with_state_among_bounded_and_private_locator_resolution() -> None:
    db, library_repo, song_repo, _, _, _, _, song_state_repo, _ = _make_library_db()
    songs = [_domain_song("a.mp3"), _domain_song("b.mp3"), _domain_song("c.mp3")]
    song_repo.get_song_ids_by_normalized_paths = MagicMock(
        return_value={(1, "a.mp3"): 10, (1, "b.mp3"): 11, (1, "c.mp3"): 12}
    )
    song_state_repo.get_song_states_for_songs = MagicMock(
        return_value={10: {"processed", "hydrated"}, 11: {"hydrated"}, 12: {"processed"}}
    )
    song_repo.get_songs_by_ids = MagicMock(return_value=[_row(), _row(12, "c.mp3")])
    library_repo.get_libraries_by_ids = MagicMock(return_value=[dict(_LIBRARY_ROW)])

    result = db.list_songs_with_state_among("processed", library=_TEST_LIBRARY, songs=songs)

    # Only the in-state songs survive, ordered deterministically.
    assert [c.identity.normalized_path for c in result] == ["a.mp3", "c.mp3"]
    first = result[0]
    assert isinstance(first, SongStateCandidate)
    assert first.identity == SongIdentity(library=_TEST_LIBRARY, normalized_path="a.mp3")
    assert first.song.normalized_path == "a.mp3"
    assert first.states == ("hydrated", "processed")  # sorted state names, never ids
    assert not hasattr(first.song, "song_id")
    assert not hasattr(first.song, "library_id")
    assert not hasattr(first.identity, "song_id")
    # The input locators are resolved to private ids inside persistence; the
    # library-wide read is never used.
    song_repo.get_song_ids_by_normalized_paths.assert_called_once_with([(1, "a.mp3"), (1, "b.mp3"), (1, "c.mp3")])
    song_state_repo.list_songs_in_state.assert_not_called()
    # Membership is checked only over the resolved input ids.
    song_state_repo.get_song_states_for_songs.assert_called_once_with([10, 11, 12])
    # Only the filtered (in-state) ids are fetched.
    song_repo.get_songs_by_ids.assert_called_once_with([10, 12])


@pytest.mark.spec("20261221-073411-reading-the-songs-in-a-state-is-library-scoped-deterministic-and-bounded")
@pytest.mark.unit
@pytest.mark.proves("empty input or unknown library gives an empty list")
def test_list_songs_with_state_among_empty_input_short_circuits() -> None:
    db, library_repo, song_repo, _, _, _, _, song_state_repo, _ = _make_library_db()

    assert db.list_songs_with_state_among("processed", library=_TEST_LIBRARY, songs=[]) == []
    library_repo.get_library_by_uuid.assert_not_called()
    song_repo.get_song_ids_by_normalized_paths.assert_not_called()
    song_state_repo.get_song_states_for_songs.assert_not_called()
    song_repo.get_songs_by_ids.assert_not_called()


@pytest.mark.spec("20261221-073411-reading-the-songs-in-a-state-is-library-scoped-deterministic-and-bounded")
@pytest.mark.unit
@pytest.mark.proves("empty input or unknown library gives an empty list")
def test_list_songs_with_state_among_unresolvable_library_is_scoped_miss() -> None:
    db, library_repo, song_repo, _, _, _, _, song_state_repo, _ = _make_library_db()
    library_repo.get_library_by_uuid = MagicMock(return_value=None)

    assert db.list_songs_with_state_among("processed", library=_TEST_LIBRARY, songs=[_domain_song("a.mp3")]) == []
    song_repo.get_song_ids_by_normalized_paths.assert_not_called()
    song_state_repo.get_song_states_for_songs.assert_not_called()
    song_repo.get_songs_by_ids.assert_not_called()


@pytest.mark.spec("20261221-073411-reading-the-songs-in-a-state-is-library-scoped-deterministic-and-bounded")
@pytest.mark.unit
@pytest.mark.proves("never consults other libraries")
def test_list_songs_with_state_among_multi_library_path_does_not_leak() -> None:
    db, library_repo, song_repo, _, _, _, _, song_state_repo, _ = _make_library_db()
    lib_a = LibraryIdentity(library_uuid="00000000-0000-0000-0000-00000000000a", name="A", root_path="/a")
    library_a_row = {
        **_LIBRARY_ROW,
        "library_uuid": "00000000-0000-0000-0000-00000000000a",
        "name": "A",
        "path": "/a",
    }
    # Library A resolves to id 1; a same-named path exists in library B (id 99)
    # but must never be consulted because the input belongs to library A only.
    library_repo.get_library_by_uuid = MagicMock(return_value=library_a_row)
    song_repo.get_song_ids_by_normalized_paths = MagicMock(return_value={(1, "shared.mp3"): 10})
    song_state_repo.get_song_states_for_songs = MagicMock(return_value={10: {"processed"}, 99: {"processed"}})
    song_repo.get_songs_by_ids = MagicMock(return_value=[_row(10, "shared.mp3")])
    library_repo.get_libraries_by_ids = MagicMock(return_value=[library_a_row])

    result = db.list_songs_with_state_among("processed", library=lib_a, songs=[_domain_song("shared.mp3")])

    # Only library A's private id is resolved; library B is never consulted.
    song_repo.get_song_ids_by_normalized_paths.assert_called_once_with([(1, "shared.mp3")])
    song_state_repo.get_song_states_for_songs.assert_called_once_with([10])
    song_repo.get_songs_by_ids.assert_called_once_with([10])
    assert [c.identity.normalized_path for c in result] == ["shared.mp3"]
    assert result[0].identity.library == lib_a


_MALFORMED_LIBRARY = LibraryIdentity(library_uuid="not-a-uuid", name="Malformed", root_path="/malformed")


@pytest.mark.unit
class TestUnknownAndMalformedLibraryUuidRejection:
    """ADR-048 locator contract: unknown or malformed library UUIDs fail closed.

    There is no name or integer fallback: single-locator reads miss with
    ``None``, single-locator writes raise ``LookupError``, and set-based reads
    resolve to an empty result.
    """

    @pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
    @pytest.mark.proves("no other identifier is tried instead")
    def test_get_song_unknown_uuid_is_none_and_queries_the_uuid(self) -> None:
        db, library_repo, song_repo, _, _, _, _, _, _ = _make_library_db()
        library_repo.get_library_by_uuid.return_value = None

        result = db.get_song(SongIdentity(library=_MALFORMED_LIBRARY, normalized_path="a.mp3"))

        assert result is None
        library_repo.get_library_by_uuid.assert_called_once_with("not-a-uuid")
        song_repo.get_song_by_normalized_path.assert_not_called()

    @pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
    @pytest.mark.proves("it is refused or returns nothing")
    def test_list_songs_by_identity_unresolved_uuid_is_empty(self) -> None:
        db, library_repo, song_repo, _, _, _, _, _, _ = _make_library_db()
        library_repo.get_library_ids_by_uuids.return_value = {}
        locator = SongIdentity(library=_MALFORMED_LIBRARY, normalized_path="a.mp3")

        assert db.list_songs_by_identity([locator]) == []
        library_repo.get_library_ids_by_uuids.assert_called_once_with(["not-a-uuid"])
        song_repo.get_song_ids_by_normalized_paths.assert_not_called()


# ── Atomic batch upsert (create-only / single transaction) ─────────────────


@pytest.mark.spec("20261221-073410-adding-songs-initialises-their-state-in-one-transaction-or-adds-nothing")
@pytest.mark.unit
@pytest.mark.proves("A batch commits exactly once and returns locators in input order")
def test_add_songs_to_library_batch_commits_once_and_preserves_order() -> None:
    """The batch intent seeds only new paths, commits once, returns input order."""
    db, _library_repo, song_repo, _, _, _, _, song_state_repo, _ = _make_library_db()
    song_repo.list_existing_song_paths = MagicMock(return_value=["/music/existing.mp3"])
    # The repository's RETURNING rows are intentionally in the wrong order; the
    # batch must resolve new ids by path, not positionally.
    song_repo.upsert_songs_for_library = MagicMock(return_value=[11, 10])
    song_repo.get_song_ids_by_paths = MagicMock(return_value={"/music/new.mp3": 10})
    commands = [
        SongUpsertInput(
            library=_TEST_LIBRARY,
            path="/music/new.mp3",
            scan=SongScanUpdate(normalized_path="new.mp3", file_size=1, modified_time=2),
        ),
        SongUpsertInput(
            library=_TEST_LIBRARY,
            path="/music/existing.mp3",
            scan=SongScanUpdate(normalized_path="existing.mp3", file_size=3, modified_time=4),
        ),
    ]

    result = db.add_songs_to_library_batch(commands)

    assert result == [
        SongIdentity(library=_TEST_LIBRARY, normalized_path="new.mp3"),
        SongIdentity(library=_TEST_LIBRARY, normalized_path="existing.mp3"),
    ]
    # One upsert for the whole batch, explicitly not committing (the facade owns
    # the single transaction).
    upsert_args, upsert_kwargs = song_repo.upsert_songs_for_library.call_args
    assert upsert_kwargs == {"commit": False}
    assert [payload["path"] for payload in upsert_args[1]] == ["/music/new.mp3", "/music/existing.mp3"]
    # New ids are resolved by path (never by RETURNING position); only the genuinely
    # new path (id 10) is initialized, not the existing one (id 11 in RETURNING).
    song_repo.get_song_ids_by_paths.assert_called_once_with(1, ["/music/new.mp3"])
    song_state_repo.initialize_song_states.assert_called_once_with([10], commit=False)
    # Exactly one commit; no rollback on the success path.
    db.songs._session.commit.assert_called_once_with()
    db.songs._session.rollback.assert_not_called()


@pytest.mark.spec("20261221-073410-adding-songs-initialises-their-state-in-one-transaction-or-adds-nothing")
@pytest.mark.unit
@pytest.mark.proves("so a failure in any library adds nothing from any of them")
def test_add_songs_to_library_batch_rolls_back_on_state_init_failure() -> None:
    """An injected state-init failure rolls back the whole batch and propagates."""
    db, _, song_repo, _, _, _, _, song_state_repo, _ = _make_library_db()
    song_repo.list_existing_song_paths = MagicMock(return_value=[])
    song_repo.upsert_songs_for_library = MagicMock(return_value=[42])
    song_repo.get_song_ids_by_paths = MagicMock(return_value={"/music/a.mp3": 42})
    song_state_repo.initialize_song_states = MagicMock(side_effect=RuntimeError("state init failed"))
    command = SongUpsertInput(
        library=_TEST_LIBRARY,
        path="/music/a.mp3",
        scan=SongScanUpdate(normalized_path="a.mp3", file_size=1, modified_time=2),
    )

    with pytest.raises(RuntimeError, match="state init failed"):
        db.add_songs_to_library_batch([command])

    db.songs._session.rollback.assert_called_once_with()
    db.songs._session.commit.assert_not_called()


_OTHER_LIBRARY = LibraryIdentity(library_uuid="08042357-9a97-5066-a9bf-bcab3b77ec8b", name="Other")


def _two_library_batch() -> tuple[LibraryDb, MagicMock, MagicMock, list[SongUpsertInput]]:
    """A batch of songs from two libraries, interleaved: TestLib (id 1) and Other (id 2)."""
    db, library_repo, song_repo, _, _, _, _, song_state_repo, _ = _make_library_db()
    ids = {_TEST_LIBRARY.library_uuid: 1, _OTHER_LIBRARY.library_uuid: 2}
    library_repo.get_library_by_uuid.side_effect = lambda uuid: {"id": ids[uuid], "library_uuid": uuid}
    song_repo.list_existing_song_paths = MagicMock(return_value=[])
    song_repo.upsert_songs_for_library = MagicMock(side_effect=lambda _id, payloads, **_: list(range(len(payloads))))
    song_repo.get_song_ids_by_paths = MagicMock(
        side_effect=lambda library_id, paths: {path: library_id * 100 + n for n, path in enumerate(paths)}
    )
    commands = [
        SongUpsertInput(
            library=library, path=path, scan=SongScanUpdate(normalized_path=path[1:], file_size=1, modified_time=2)
        )
        for library, path in [(_TEST_LIBRARY, "/a.mp3"), (_OTHER_LIBRARY, "/b.mp3"), (_TEST_LIBRARY, "/c.mp3")]
    ]
    return db, song_repo, song_state_repo, commands


@pytest.mark.spec("20261221-073410-adding-songs-initialises-their-state-in-one-transaction-or-adds-nothing")
@pytest.mark.unit
@pytest.mark.proves("each library's songs are written under that library, all in the same transaction")
def test_a_batch_spanning_libraries_writes_each_library_in_one_transaction() -> None:
    db, song_repo, song_state_repo, commands = _two_library_batch()

    result = db.add_songs_to_library_batch(commands)

    written = [
        (call.args[0], [p["path"] for p in call.args[1]]) for call in song_repo.upsert_songs_for_library.call_args_list
    ]
    assert written == [(1, ["/a.mp3", "/c.mp3"]), (2, ["/b.mp3"])]
    initialized = [call.args[0] for call in song_state_repo.initialize_song_states.call_args_list]
    assert initialized == [[100, 101], [200]]
    assert [(song.library, song.normalized_path) for song in result] == [
        (_TEST_LIBRARY, "a.mp3"),
        (_OTHER_LIBRARY, "b.mp3"),
        (_TEST_LIBRARY, "c.mp3"),
    ]
    db.songs._session.commit.assert_called_once_with()


@pytest.mark.spec("20261221-073410-adding-songs-initialises-their-state-in-one-transaction-or-adds-nothing")
@pytest.mark.unit
@pytest.mark.proves("a failure in any library adds nothing from any of them")
def test_a_failure_in_one_library_adds_nothing_from_any_library() -> None:
    db, _song_repo, song_state_repo, commands = _two_library_batch()
    song_state_repo.initialize_song_states = MagicMock(side_effect=[None, RuntimeError("state init failed")])

    with pytest.raises(RuntimeError, match="state init failed"):
        db.add_songs_to_library_batch(commands)

    db.songs._session.rollback.assert_called_once_with()
    db.songs._session.commit.assert_not_called()
