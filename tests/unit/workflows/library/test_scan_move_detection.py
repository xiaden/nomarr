"""Behavioral regressions for move detection in the library scan workflows.

Both ``scan_library_quick_workflow`` and ``scan_library_full_workflow`` must
reconcile detected relocations *before* treating a missing path as a delete and a
newly discovered path as an insert. These tests drive the real
``detect_move_for_new_file`` / ``relocate_song`` component (only chromaprint
decoding and the bounded DB candidate lookup are stubbed) through the workflow so
the wiring itself is exercised:

* moves within one changed folder,
* moves across two changed folders,
* moves from a folder that vanished entirely into a discovered location,
* the bounded DB-candidate lookup for otherwise-unmatched new files, and its
  rejection when the matched source is still present on disk,
* multi-move / multi-new batches reconciled per file,
* quick-scan skipping of unchanged cached folders,
* one chromaprint decode per genuine new file (bounded, never whole-library),
* negatives: a genuinely new file is still inserted, and a genuinely missing
  file is still removed.

The bounded design no longer holds a whole-library in-memory candidate set; the
per-new-file lookup is authoritative and every genuine new file computes its own
chromaprint exactly once.
"""

from __future__ import annotations

import errno
import functools
import os
from contextlib import ExitStack, contextmanager
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, cast
from unittest.mock import MagicMock, patch

import pytest

import nomarr.components.library.file_batch_scanner_comp as scanner_comp
import nomarr.components.library.move_detection_comp as move_comp
import nomarr.components.library.scan_absence_comp as absence_comp
import nomarr.workflows.library.scan_library_full_wf as full_wf
import nomarr.workflows.library.scan_library_quick_wf as quick_wf
from nomarr.components.library.file_batch_scanner_comp import FileBatchResult
from nomarr.components.library.folder_analysis_comp import FolderDiscovery
from nomarr.components.library.scan_absence_comp import authorize_absent
from nomarr.components.library.song_query_types import StateTaggedSong
from nomarr.helpers.constants.file_states import (
    STATE_ERRORED,
    STATE_HYDRATED,
    STATE_NOT_ERRORED,
    STATE_NOT_HYDRATED,
    STATE_NOT_SCANNED,
    STATE_SCANNED,
)
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.library_domain_dataclasses import LibraryFolder
from nomarr.helpers.dataclasses.song_command_dataclass import (
    LibraryIdentity,
    SongIdentity,
)
from nomarr.helpers.dataclasses.song_dataclass import ChromaprintSongMatches, Song
from nomarr.helpers.dataclasses.song_state_candidate_dataclass import SongStateCandidate

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

_MOVEMENT_MODULE = "nomarr.components.library.move_detection_comp"

# The production persistence window is the first ``limit`` rows; the repository
# fetches one sentinel row beyond it to detect truncation.
_NOMINAL_CANDIDATE_LIMIT = 50

_LIBRARY = Library(library_uuid="45064f6d-d92e-5179-ad4d-6a15c1354737", name="Main Library", root_path="/music")
_LIBRARY_IDENTITY = LibraryIdentity(
    library_uuid="45064f6d-d92e-5179-ad4d-6a15c1354737", name="Main Library", root_path="/music"
)


def _song(path: str, normalized_path: str, chromaprint: str | None, duration: float | None = 180.0) -> Song:
    return Song(
        path=path,
        normalized_path=normalized_path,
        file_size=1000,
        modified_time=2000,
        duration_seconds=duration,
        chromaprint=chromaprint,
        needs_tagging=False,
        tagged=False,
        calibration_hash=None,
        write_claimed_by=None,
        last_tagged_at=None,
        scanned_at=None,
        created_at=0,
    )


def _carrier(song: Song) -> StateTaggedSong:
    return StateTaggedSong(
        candidate=SongStateCandidate(
            identity=SongIdentity(library=_LIBRARY_IDENTITY, normalized_path=song.normalized_path),
            song=song,
            states=(),
        ),
        has_tagged_state=True,
    )


def _entry(path: str, normalized_path: str, *, duration: float | None = None) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "path": path,
        "normalized_path": normalized_path,
        "file_size": 2048,
        "modified_time": 9999,
        "scanned_at": 1,
    }
    if duration is not None:
        entry["duration_seconds"] = duration
    return entry


def _batch(
    *,
    entries: list[dict[str, Any]] | None = None,
    discovered: set[str] | None = None,
    enumerated: set[str] | None = None,
    files_failed: int = 0,
    warnings: list[str] | None = None,
) -> FileBatchResult:
    entries = entries or []
    batch = FileBatchResult(
        file_entries=entries,
        discovered_paths=discovered or set(),
        new_file_paths={e["path"] for e in entries},
        stats={"files_updated": 0, "files_failed": files_failed, "files_skipped": 0},
        warnings=list(warnings or []),
    )
    if enumerated is not None:
        batch.enumerated_entries = set(enumerated)  # type: ignore[attr-defined]
    return batch


def _fake_library_path(path: str, db: Any) -> Any:
    return SimpleNamespace(is_valid=lambda: True, absolute=path)


def _fake_library_path_in_library(path: str, library_name: str, library_root: str, **_kwargs: Any) -> Any:
    return SimpleNamespace(is_valid=lambda: True, absolute=path)


@contextmanager
def _patched_scan(
    module: Any,
    *,
    folders: list[SimpleNamespace],
    existing: dict[str, dict[str, StateTaggedSong]],
    batches: dict[str, FileBatchResult],
    db_folder_paths: set[str] | None = None,
    chromaprint_by_path: dict[str, str] | None = None,
    db_candidates: list[Song] | None = None,
    candidates_complete: bool = True,
    cached_folders: dict[str, SimpleNamespace] | None = None,
    folder_errors: dict[str, Exception] | None = None,
    folder_transient_errors: dict[str, Exception] | None = None,
    real_scan_listdir_errors: dict[str, Exception] | None = None,
    present_paths: set[str] | None = None,
    enumerated_entries: dict[str, set[str]] | None = None,
    uninspected_paths: set[str] | None = None,
    spy_detect: bool = False,
) -> Iterator[SimpleNamespace]:
    """Patch one scan workflow module and the move-detection chromaprint edges.

    ``existing`` maps a folder rel path to its mutable DB carrier map; ``batches``
    maps a folder absolute path to the ``FileBatchResult`` the scan returns. Only
    the expensive chromaprint decode and the bounded DB candidate lookup are
    stubbed; move matching/application runs for real against a mocked ``Database``.

    ``present_paths`` overrides the set of paths believed present on disk; it defaults
    to the union of every batch's ``discovered_paths`` (so undiscovered persisted rows
    are genuinely absent). ``enumerated_entries`` is the raw-listings witness keyed by
    folder rel path (key presence = reconciliation authority, value = that folder's
    raw names). When omitted it is derived from the present/discovered paths and the
    discovered folder set, so every walked folder is an enumerated key (an empty value
    means "listed this pass with nothing in it"). Because a move removes the
    row from its old normalized folder, a successful ``move_library_song`` removes
    the source carrier from the per-folder mapping — mirroring production, where
    the exact-folder walk accessor no longer returns a relocated row under its old
    folder.

    ``cached_folders`` seeds the quick-scan folder cache so unchanged folders can be
    skipped. ``folder_errors`` maps a folder absolute path to an exception raised on
    every walk attempt; ``folder_transient_errors`` raises only on the first attempt.
    ``real_scan_listdir_errors`` selects the REAL-CALLER seam: when provided, the
    workflow is NOT given a patched ``scan_folder_files`` — it calls the real component,
    whose folder enumeration is driven by a patched ``os.listdir`` that raises
    ``real_scan_listdir_errors[absolute_path]`` for a mapped path and returns ``[]``
    otherwise (so unmapped real folders scan as legitimately empty). In that mode
    ``mocks.scan_folder_files`` is intentionally absent; use ``mocks.save_folder_record``
    and ``_removed_paths(ctx.mocks.remove_deleted)`` instead. ``spy_detect`` patches the
    workflow's ``detect_move_for_new_file`` with a spy that
    calls the real function, exposing it as ``mocks.detect``.
    """
    db = MagicMock()
    db.library = MagicMock()
    db.library.count_songs_for_library.return_value = 0
    db.library.get_conversion.return_value = None  # no song is flagged for re-acquiring

    candidates = db_candidates or []

    def _destination(command: Any) -> SongIdentity:
        # Persistence semantics: after a move the source row no longer lives under
        # its old normalized folder, so the carrier is removed from the per-folder
        # mapping. Cleanup therefore must not re-delete a relocated row.
        source_normalized = command.song_identity.normalized_path
        for folder_map in existing.values():
            for key, carrier in list(folder_map.items()):
                if carrier.candidate.song.normalized_path == source_normalized:
                    del folder_map[key]
                    break
        return SongIdentity(library=command.song_identity.library, normalized_path=command.scan.normalized_path)

    db.library.move_library_song.side_effect = _destination

    chromaprints = chromaprint_by_path or {}
    errors = folder_errors or {}
    transient_errors = folder_transient_errors or {}
    real_scan_errors = real_scan_listdir_errors or {}
    transient_attempts: dict[str, int] = {}
    discovered = set()
    for batch in batches.values():
        discovered |= batch.discovered_paths
    present = set(present_paths) if present_paths is not None else set(discovered)

    # The corroboration witness consumed by ``authorize_absent``. Key presence is the
    # reconciliation authority; the value is the folder's raw listing names.
    if enumerated_entries is not None:
        names: dict[str, set[str]] = {rel: set(values) for rel, values in enumerated_entries.items()}
    else:
        names = {}

        def _add_name(folder_rel: str, name: str) -> None:
            names.setdefault(folder_rel, set()).add(name)

        for folder in folders:
            rel = folder.rel_path
            if rel:
                _add_name("", rel.split("/", 1)[0])
            names.setdefault(rel, set())
        for abs_path in present:
            rel = abs_path[len("/music/") :] if abs_path.startswith("/music/") else abs_path.lstrip("/")
            components = rel.split("/")
            if components and components[0]:
                _add_name("", components[0])
            for index in range(1, len(components)):
                _add_name("/".join(components[:index]), components[index])

    def _folder_rel(folder_path: str) -> str:
        return folder_path.removeprefix("/music/")

    def _compute(library_path: Any) -> tuple[str, float | None]:
        return chromaprints[library_path.absolute], None

    def _scan_folder(**kw: Any) -> FileBatchResult:
        folder_path = str(kw["folder_path"])
        if folder_path in errors:
            raise errors[folder_path]
        if folder_path in transient_errors:
            attempt = transient_attempts.get(folder_path, 0)
            transient_attempts[folder_path] = attempt + 1
            if attempt == 0:
                raise transient_errors[folder_path]
        batch = batches[folder_path]
        batch.enumerated_entries = set(names.get(_folder_rel(folder_path), ())) | set(
            getattr(batch, "enumerated_entries", ())
        )
        return batch

    exact_returns: list[tuple[str, dict[str, StateTaggedSong]]] = []

    def _exact_folder_rows(rel: str) -> dict[str, StateTaggedSong]:
        # Production ``get_songs_in_exact_folder`` returns only the requested
        # folder's direct members. Model that so the per-folder WALK working set
        # never includes nested descendant rows.
        rows = dict(existing.get(rel, {}))
        exact_returns.append((rel, rows))
        return rows

    def _songs_page(after_normalized_path: str | None, limit: int) -> list[Song]:
        # Production ``list_songs_after_normalized_path`` returns one bounded page
        # of the library's songs ordered by ``normalized_path``. Model that over ALL
        # carriers currently in ``existing`` (a relocated carrier is removed from
        # its source folder), honoring the exclusive cursor and the limit.
        rows = [carrier.candidate.song for folder_map in existing.values() for carrier in folder_map.values()]
        rows.sort(key=lambda song: song.normalized_path)
        if after_normalized_path is not None:
            rows = [song for song in rows if song.normalized_path > after_normalized_path]
        return rows[:limit]

    def _songs_page_call(_library: Any, *, after_normalized_path: str | None, limit: int) -> list[Song]:
        return _songs_page(after_normalized_path, limit)

    db.library.list_songs_after_normalized_path.side_effect = _songs_page_call

    mocks = SimpleNamespace()
    with ExitStack() as stack:
        stack.enter_context(patch.object(module, "resolve_library_for_scan", return_value=_LIBRARY))
        stack.enter_context(patch.object(module, "validate_library_root"))
        stack.enter_context(patch.object(module, "get_folder_rel_paths", return_value=db_folder_paths or set()))
        stack.enter_context(patch.object(module, "get_cached_folders", return_value=cached_folders or {}))
        if hasattr(module, "get_song_stat_facts"):
            stack.enter_context(patch.object(module, "get_song_stat_facts", return_value={}))
        stack.enter_context(
            patch.object(
                module,
                "discover_library_folders",
                return_value=FolderDiscovery(
                    folders=cast("Any", folders),
                    uninspected_rel_paths=set(uninspected_paths or ()),
                    enumerated_entries={rel: frozenset(values) for rel, values in names.items()},
                ),
            )
        )
        mocks.get_songs_in_exact_folder = stack.enter_context(
            patch.object(
                module, "get_songs_in_exact_folder", side_effect=lambda _db, _lib, rel: _exact_folder_rows(rel)
            )
        )
        mocks.get_songs_page = db.library.list_songs_after_normalized_path
        mocks.exact_returns = exact_returns
        if real_scan_listdir_errors is None:
            mocks.scan_folder_files = stack.enter_context(
                patch.object(module, "scan_folder_files", side_effect=_scan_folder)
            )
        else:

            def _raise_or_empty(path: str) -> list[str]:
                if path in real_scan_errors:
                    raise real_scan_errors[path]
                return []

            stack.enter_context(
                patch(f"{scanner_comp.__name__}.os.listdir", side_effect=_raise_or_empty),
            )
        upsert_returns: list[tuple[list[dict[str, Any]], list[MagicMock]]] = []

        def _upsert(_db: Any, _lib: Any, entries: list[dict[str, Any]], *_a: Any) -> list[MagicMock]:
            identities = [MagicMock() for _ in entries]
            upsert_returns.append((list(entries), identities))
            return identities

        mocks.upsert = stack.enter_context(patch.object(module, "upsert_scanned_files", side_effect=_upsert))
        mocks.upsert_returns = upsert_returns
        mocks.transition_song_state = stack.enter_context(patch.object(module, "transition_song_state"))
        mocks.remove_deleted = stack.enter_context(
            patch.object(module, "remove_deleted_files", side_effect=lambda _db, _lib, paths: len(paths))
        )
        mocks.save_folder_record = stack.enter_context(patch.object(module, "save_folder_record"))
        mocks.cleanup_stale_folders = stack.enter_context(patch.object(module, "cleanup_stale_folders"))
        stack.enter_context(patch.object(module, "cleanup_orphaned_tags_workflow"))
        stack.enter_context(patch.object(module, "update_scan_progress"))
        stack.enter_context(patch.object(module, "mark_scan_completed"))

        stack.enter_context(
            patch(f"{_MOVEMENT_MODULE}.build_library_path_in_library", side_effect=_fake_library_path_in_library)
        )
        mocks.compute_chromaprint = stack.enter_context(
            patch(f"{_MOVEMENT_MODULE}.compute_chromaprint_and_duration_for_file", side_effect=_compute)
        )

        def _candidates(_db: Any, _lib: Any, chromaprint: str) -> ChromaprintSongMatches:
            matched = [c for c in candidates if c.chromaprint == chromaprint]
            if candidates_complete:
                return ChromaprintSongMatches(songs=tuple(matched), complete=True)
            # Truncated lookup: only the nominal window is visible; the sentinel
            # row (matched[limit]) stays hidden behind ``complete=False``.
            return ChromaprintSongMatches(songs=tuple(matched[:_NOMINAL_CANDIDATE_LIMIT]), complete=False)

        stack.enter_context(patch(f"{_MOVEMENT_MODULE}.find_move_candidates_by_chromaprint", side_effect=_candidates))
        if spy_detect:
            mocks.detect = stack.enter_context(
                patch.object(module, "detect_move_for_new_file", side_effect=move_comp.detect_move_for_new_file)
            )

        yield SimpleNamespace(db=db, mocks=mocks)


@pytest.fixture(params=["quick", "full"])
def workflow(request: pytest.FixtureRequest) -> tuple[Any, Any]:
    """Return ``(module, callable)`` for each scan workflow implementation."""
    if request.param == "quick":
        return quick_wf, quick_wf.scan_library_quick_workflow
    return full_wf, full_wf.scan_library_full_workflow


def _folder(rel_path: str, file_count: int = 1) -> SimpleNamespace:
    return SimpleNamespace(rel_path=rel_path, abs_path=f"/music/{rel_path}", mtime=100, file_count=file_count, files={})


def _upsert_paths(mock: MagicMock) -> set[str]:
    paths: set[str] = set()
    for call in mock.call_args_list:
        for entry in call.args[2]:
            paths.add(entry["path"])
    return paths


def _removed_paths(mock: MagicMock) -> set[str]:
    paths: set[str] = set()
    for call in mock.call_args_list:
        paths.update(call.args[2])
    return paths


def _force_orphan_page_size(monkeypatch: pytest.MonkeyPatch, size: int = 2) -> None:
    """Bound the full-scan orphan sweep's page size without a workflow constant.

    The workflow-private ``_ORPHAN_RECOVERY_BATCH_SIZE`` is deleted in the Part C
    split; the bounded-paging contract now lives in the absence component's
    ``iter_orphaned_absent_paths(..., page_size=...)``. Bind the page size there so
    the sweep still runs for real while exercising multi-page termination.
    """
    monkeypatch.setattr(
        full_wf,
        "iter_orphaned_absent_paths",
        functools.partial(absence_comp.iter_orphaned_absent_paths, page_size=size),
    )


def _scanned_paths(mock: MagicMock) -> set[str]:
    return {str(call.kwargs["folder_path"]) for call in mock.call_args_list}


def _cached_folder(rel_path: str, *, mtime: int = 100, file_count: int = 1) -> SimpleNamespace:
    """A cached folder record matching :func:`_folder` when mtime/count are unchanged."""
    return SimpleNamespace(
        rel_path=rel_path, abs_path=f"/music/{rel_path}", mtime=mtime, file_count=file_count, files={}
    )


@pytest.mark.unit
@pytest.mark.mocked
class TestScanMoveDetection:
    def _run(self, module: Any, callable_: Any, db: MagicMock, **kwargs: Any) -> dict[str, Any]:
        assert module in (quick_wf, full_wf)
        return cast("dict[str, Any]", callable_(db, _LIBRARY))

    @pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
    def test_move_within_changed_folder_is_applied_not_deleted_and_added(self, workflow: tuple[Any, Any]) -> None:
        module, callable_ = workflow
        old = _song("/music/old/a.flac", "old/a.flac", "cp-a")
        new = _entry("/music/new/a.flac", "new/a.flac")
        with _patched_scan(
            module,
            folders=[_folder("f1")],
            existing={"f1": {old.path: _carrier(old)}},
            batches={"/music/f1": _batch(entries=[new], discovered={new["path"]})},
            chromaprint_by_path={new["path"]: "cp-a"},
            db_candidates=[old],
        ) as ctx:
            result = self._run(module, callable_, ctx.db)

        ctx.db.library.move_library_song.assert_called_once()
        command = ctx.db.library.move_library_song.call_args.args[0]
        assert command.song_identity.normalized_path == "old/a.flac"
        assert command.new_path == "/music/new/a.flac"
        assert new["path"] not in _upsert_paths(ctx.mocks.upsert)
        assert old.path not in _removed_paths(ctx.mocks.remove_deleted)
        assert result["files_moved"] == 1
        assert result["files_added"] == 0
        assert result["files_removed"] == 0

    @pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
    def test_move_across_two_changed_folders_is_applied(self, workflow: tuple[Any, Any]) -> None:
        module, callable_ = workflow
        old = _song("/music/a/old.flac", "a/old.flac", "cp-shared")
        new = _entry("/music/b/new.flac", "b/new.flac")
        with _patched_scan(
            module,
            folders=[_folder("a"), _folder("b")],
            existing={"a": {old.path: _carrier(old)}, "b": {}},
            batches={
                "/music/a": _batch(discovered=set()),
                "/music/b": _batch(entries=[new], discovered={new["path"]}),
            },
            chromaprint_by_path={new["path"]: "cp-shared"},
            db_candidates=[old],
        ) as ctx:
            result = self._run(module, callable_, ctx.db)

        ctx.db.library.move_library_song.assert_called_once()
        command = ctx.db.library.move_library_song.call_args.args[0]
        assert command.song_identity.normalized_path == "a/old.flac"
        assert command.new_path == "/music/b/new.flac"
        assert new["path"] not in _upsert_paths(ctx.mocks.upsert)
        assert old.path not in _removed_paths(ctx.mocks.remove_deleted)
        assert result["files_moved"] == 1

    @pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_move_from_vanished_folder_into_discovered_location_is_applied(self, workflow: tuple[Any, Any]) -> None:
        module, callable_ = workflow
        old = _song("/music/gone/old.flac", "gone/old.flac", "cp-vanished")
        new = _entry("/music/fresh/new.flac", "fresh/new.flac")
        with _patched_scan(
            module,
            folders=[_folder("fresh")],
            existing={"gone": {old.path: _carrier(old)}, "fresh": {}},
            batches={"/music/fresh": _batch(entries=[new], discovered={new["path"]})},
            db_folder_paths={"gone"},
            chromaprint_by_path={new["path"]: "cp-vanished"},
            db_candidates=[old],
        ) as ctx:
            result = self._run(module, callable_, ctx.db)

        ctx.db.library.move_library_song.assert_called_once()
        command = ctx.db.library.move_library_song.call_args.args[0]
        assert command.song_identity.normalized_path == "gone/old.flac"
        assert command.new_path == "/music/fresh/new.flac"
        assert new["path"] not in _upsert_paths(ctx.mocks.upsert)
        assert old.path not in _removed_paths(ctx.mocks.remove_deleted)
        assert result["files_moved"] == 1

    @pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
    def test_db_candidate_lookup_detects_move_for_unmatched_new_file(self, workflow: tuple[Any, Any]) -> None:
        """A new file is looked up per-file in the DB and moved instead of
        inserted, when the matched source is genuinely absent from disk."""
        module, callable_ = workflow
        old = _song("/music/f1/old.flac", "f1/old.flac", "cp-unrelated")
        new = _entry("/music/f1/new.flac", "f1/new.flac")
        # The DB candidate lives in a folder that has vanished entirely, so its
        # path is genuinely absent from disk and the relocation is legitimate.
        vanished = _song("/music/gone/z.flac", "gone/z.flac", "cp-move")
        with _patched_scan(
            module,
            folders=[_folder("f1")],
            existing={"f1": {old.path: _carrier(old)}},
            batches={"/music/f1": _batch(entries=[new], discovered={new["path"]})},
            db_folder_paths={"gone"},
            chromaprint_by_path={new["path"]: "cp-move"},
            db_candidates=[vanished],
        ) as ctx:
            result = self._run(module, callable_, ctx.db)

        ctx.db.library.move_library_song.assert_called_once()
        command = ctx.db.library.move_library_song.call_args.args[0]
        assert command.song_identity.normalized_path == "gone/z.flac"
        assert command.new_path == "/music/f1/new.flac"
        assert new["path"] not in _upsert_paths(ctx.mocks.upsert)
        # The unrelated missing file is truly missing and is still removed.
        assert old.path in _removed_paths(ctx.mocks.remove_deleted)
        assert result["files_moved"] == 1
        assert result["files_removed"] == 1

    @pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
    def test_db_candidate_lookup_rejects_match_to_still_present_source(self, workflow: tuple[Any, Any]) -> None:
        """A DB chromaprint match whose source is still present on disk must not
        be relocated: the live row keeps its path and the new file is inserted."""
        module, callable_ = workflow
        # A chromaprint-bearing missing candidate forces the move pass to run,
        # but does not match the new file.
        trigger = _song("/music/f1/trigger.flac", "f1/trigger.flac", "cp-trigger")
        new = _entry("/music/f1/new.flac", "f1/new.flac")
        # The DB candidate is a live song: its path is discovered this scan.
        live = _song("/music/f1/live.flac", "f1/live.flac", "cp-move")
        with _patched_scan(
            module,
            folders=[_folder("f1")],
            existing={"f1": {trigger.path: _carrier(trigger)}},
            batches={"/music/f1": _batch(entries=[new], discovered={new["path"], live.path})},
            chromaprint_by_path={new["path"]: "cp-move"},
            db_candidates=[live],
        ) as ctx:
            result = self._run(module, callable_, ctx.db)

        ctx.db.library.move_library_song.assert_not_called()
        assert new["path"] in _upsert_paths(ctx.mocks.upsert)
        assert live.path not in _removed_paths(ctx.mocks.remove_deleted)
        assert result["files_moved"] == 0
        assert result["files_added"] == 1
        assert result["files_removed"] == 1

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_quick_scan_skips_unchanged_cached_folder_and_detects_move_in_changed_folder(self) -> None:
        """An unchanged cached folder is not walked or reconciled, while a move in
        a changed folder is still detected and applied."""
        stale = _song("/music/cached/stale.flac", "cached/stale.flac", "cp-stale")
        old = _song("/music/f1/old.flac", "f1/old.flac", "cp-a")
        new = _entry("/music/f1/new.flac", "f1/new.flac")
        with _patched_scan(
            quick_wf,
            folders=[_folder("cached"), _folder("f1")],
            existing={"cached": {stale.path: _carrier(stale)}, "f1": {old.path: _carrier(old)}},
            batches={"/music/f1": _batch(entries=[new], discovered={new["path"]})},
            cached_folders={"cached": _cached_folder("cached")},
            chromaprint_by_path={new["path"]: "cp-a"},
            db_candidates=[old],
        ) as ctx:
            result = quick_wf.scan_library_quick_workflow(ctx.db, _LIBRARY)

        assert _scanned_paths(ctx.mocks.scan_folder_files) == {"/music/f1"}
        walked_folders = {call.args[2] for call in ctx.mocks.get_songs_in_exact_folder.call_args_list}
        assert "cached" not in walked_folders
        assert stale.path not in _removed_paths(ctx.mocks.remove_deleted)
        ctx.db.library.move_library_song.assert_called_once()
        command = ctx.db.library.move_library_song.call_args.args[0]
        assert command.song_identity.normalized_path == "f1/old.flac"
        assert result["files_moved"] == 1
        assert result["folders_skipped"] == 1

    @pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_new_file_chromaprint_computed_once_and_inserted(self, workflow: tuple[Any, Any]) -> None:
        """Every genuine new file computes its chromaprint exactly once, misses the
        bounded lookup, and is inserted; the chromaprint-less missing row is removed."""
        module, callable_ = workflow
        old = _song("/music/f1/old.flac", "f1/old.flac", None)
        new = _entry("/music/f1/new.flac", "f1/new.flac")
        with _patched_scan(
            module,
            folders=[_folder("f1")],
            existing={"f1": {old.path: _carrier(old)}},
            batches={"/music/f1": _batch(entries=[new], discovered={new["path"]})},
            chromaprint_by_path={new["path"]: "cp-new"},
        ) as ctx:
            result = self._run(module, callable_, ctx.db)

        ctx.mocks.compute_chromaprint.assert_called_once()
        assert new["path"] in _upsert_paths(ctx.mocks.upsert)
        assert old.path in _removed_paths(ctx.mocks.remove_deleted)
        assert result["files_moved"] == 0
        assert result["files_added"] == 1
        assert result["files_removed"] == 1

    @pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
    def test_multi_move_and_new_batch_is_reconciled_per_file(self, workflow: tuple[Any, Any]) -> None:
        """A batch with two moves, one genuinely-new file, and one unmatched missing
        file reconciles each independently: moves applied, new inserted, missing removed."""
        module, callable_ = workflow
        old_a = _song("/music/f1/a-old.flac", "f1/a-old.flac", "cp-a")
        old_b = _song("/music/f1/b-old.flac", "f1/b-old.flac", "cp-b")
        gone = _song("/music/f1/gone.flac", "f1/gone.flac", None)
        new_a = _entry("/music/f1/a-new.flac", "f1/a-new.flac")
        new_b = _entry("/music/f1/b-new.flac", "f1/b-new.flac")
        brand_new = _entry("/music/f1/brand-new.flac", "f1/brand-new.flac")
        with _patched_scan(
            module,
            folders=[_folder("f1")],
            existing={
                "f1": {old_a.path: _carrier(old_a), old_b.path: _carrier(old_b), gone.path: _carrier(gone)},
            },
            batches={
                "/music/f1": _batch(
                    entries=[new_a, new_b, brand_new],
                    discovered={new_a["path"], new_b["path"], brand_new["path"]},
                ),
            },
            chromaprint_by_path={new_a["path"]: "cp-a", new_b["path"]: "cp-b", brand_new["path"]: "cp-unmatched"},
            db_candidates=[old_a, old_b],
        ) as ctx:
            result = self._run(module, callable_, ctx.db)

        moved_sources = {
            call.args[0].song_identity.normalized_path for call in ctx.db.library.move_library_song.call_args_list
        }
        assert moved_sources == {"f1/a-old.flac", "f1/b-old.flac"}
        upserted = _upsert_paths(ctx.mocks.upsert)
        assert brand_new["path"] in upserted
        assert new_a["path"] not in upserted
        assert new_b["path"] not in upserted
        removed = _removed_paths(ctx.mocks.remove_deleted)
        assert removed == {gone.path}
        assert result["files_moved"] == 2
        assert result["files_added"] == 1
        assert result["files_removed"] == 1

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_genuinely_new_file_is_inserted(self, workflow: tuple[Any, Any]) -> None:
        module, callable_ = workflow
        new = _entry("/music/f1/new.flac", "f1/new.flac")
        with _patched_scan(
            module,
            folders=[_folder("f1")],
            existing={"f1": {}},
            batches={"/music/f1": _batch(entries=[new], discovered={new["path"]})},
            chromaprint_by_path={new["path"]: "cp-new"},
        ) as ctx:
            result = self._run(module, callable_, ctx.db)

        assert new["path"] in _upsert_paths(ctx.mocks.upsert)
        ctx.db.library.move_library_song.assert_not_called()
        ctx.mocks.remove_deleted.assert_not_called()
        assert result["files_added"] == 1
        assert result["files_moved"] == 0
        assert result["files_removed"] == 0

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_genuinely_missing_file_is_removed(self, workflow: tuple[Any, Any]) -> None:
        module, callable_ = workflow
        old = _song("/music/f1/old.flac", "f1/old.flac", "cp-gone")
        with _patched_scan(
            module,
            folders=[_folder("f1")],
            existing={"f1": {old.path: _carrier(old)}},
            batches={"/music/f1": _batch(discovered=set())},
        ) as ctx:
            result = self._run(module, callable_, ctx.db)

        assert old.path in _removed_paths(ctx.mocks.remove_deleted)
        ctx.mocks.upsert.assert_not_called()
        ctx.db.library.move_library_song.assert_not_called()
        assert result["files_removed"] == 1
        assert result["files_moved"] == 0

    @pytest.mark.spec("20261224-111040-a-quick-scan-remembers-a-folder-only-after-its-missing-songs-are-removed")
    @pytest.mark.proves("A folder is remembered as checked only after the records of its missing songs are removed.")
    def test_quick_scan_caches_a_folder_only_after_its_dead_rows_are_removed(self) -> None:
        """A scan that stops before the cleanup must not leave a cache that hides the dead rows."""
        old = _song("/music/f1/old.flac", "f1/old.flac", "cp-gone")
        with _patched_scan(
            quick_wf,
            folders=[_folder("f1")],
            existing={"f1": {old.path: _carrier(old)}},
            batches={"/music/f1": _batch(discovered=set())},
        ) as ctx:
            ctx.mocks.remove_deleted.side_effect = OSError("database went away")
            with pytest.raises(OSError, match="database went away"):
                quick_wf.scan_library_quick_workflow(ctx.db, _LIBRARY)

        ctx.mocks.save_folder_record.assert_not_called()

    @pytest.mark.spec("20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record")
    @pytest.mark.proves("Only a scan that proves a file absent removes its library record")
    def test_quick_scan_caches_a_walked_folder_once_cleaned(self) -> None:
        old = _song("/music/f1/old.flac", "f1/old.flac", "cp-gone")
        with _patched_scan(
            quick_wf,
            folders=[_folder("f1")],
            existing={"f1": {old.path: _carrier(old)}},
            batches={"/music/f1": _batch(discovered=set())},
        ) as ctx:
            quick_wf.scan_library_quick_workflow(ctx.db, _LIBRARY)

        assert _removed_paths(ctx.mocks.remove_deleted) == {old.path}
        assert [call.args[2] for call in ctx.mocks.save_folder_record.call_args_list] == ["f1"]

    @pytest.mark.spec("20261221-061018-keep-library-scans-fast-and-decouple-metadata-extraction-from-ml-work")
    @pytest.mark.spec("20261221-061020-rescanning-a-library-never-resets-the-processing-state-of-songs-it-alrea")
    def test_modified_entry_is_upserted_immediately_and_new_entry_deferred(self, workflow: tuple[Any, Any]) -> None:
        """A file entry whose physical path is already a DB key for the folder is
        \"modified\": it is upserted immediately and its hydration is reset, while a
        genuinely new sibling is deferred to the later move-detection/insert step."""
        module, callable_ = workflow
        modified = _song("/music/f1/mod.flac", "f1/mod.flac", "cp-mod")
        modified_entry = _entry("/music/f1/mod.flac", "f1/mod.flac")
        new_entry = _entry("/music/f1/new.flac", "f1/new.flac")
        with _patched_scan(
            module,
            folders=[_folder("f1")],
            existing={"f1": {modified.path: _carrier(modified)}},
            batches={
                "/music/f1": _batch(
                    entries=[modified_entry, new_entry],
                    discovered={modified_entry["path"], new_entry["path"]},
                )
            },
            chromaprint_by_path={new_entry["path"]: "cp-new"},
        ) as ctx:
            result = self._run(module, callable_, ctx.db)

        # Two upsert calls: the modified entry immediately, the new entry deferred.
        assert len(ctx.mocks.upsert_returns) == 2
        immediate_entries, modified_identities = ctx.mocks.upsert_returns[0]
        deferred_entries, _ = ctx.mocks.upsert_returns[1]
        assert [e["path"] for e in immediate_entries] == [modified_entry["path"]]
        assert [e["path"] for e in deferred_entries] == [new_entry["path"]]
        # The modified path never reaches the deferred insert.
        assert modified_entry["path"] not in {e["path"] for e in deferred_entries}

        # Only the genuinely-new entry is counted as added.
        assert result["files_added"] == 1

        transition_pairs = [call.args[2:4] for call in ctx.mocks.transition_song_state.call_args_list]
        assert transition_pairs.count((STATE_NOT_SCANNED, STATE_SCANNED)) == 2
        assert transition_pairs.count((STATE_ERRORED, STATE_NOT_ERRORED)) == 2
        # The hydration reset targets the modified identities (immediate upsert),
        # never the deferred new entry.
        hydration_call = next(
            call
            for call in ctx.mocks.transition_song_state.call_args_list
            if call.args[2:4] == (STATE_HYDRATED, STATE_NOT_HYDRATED)
        )
        assert hydration_call.args[1] == modified_identities

    @pytest.mark.spec("20261221-061018-keep-library-scans-fast-and-decouple-metadata-extraction-from-ml-work")
    @pytest.mark.spec("20261221-061020-rescanning-a-library-never-resets-the-processing-state-of-songs-it-alrea")
    def test_modified_only_batch_adds_no_new_files(self, workflow: tuple[Any, Any]) -> None:
        """A batch whose only entry is an already-known path is a pure modification:
        it is upserted and hydration-reset in place, nothing is inserted, and the
        deferred insert is never reached."""
        module, callable_ = workflow
        modified = _song("/music/f1/mod.flac", "f1/mod.flac", "cp-mod")
        modified_entry = _entry("/music/f1/mod.flac", "f1/mod.flac")
        with _patched_scan(
            module,
            folders=[_folder("f1")],
            existing={"f1": {modified.path: _carrier(modified)}},
            batches={
                "/music/f1": _batch(
                    entries=[modified_entry],
                    discovered={modified_entry["path"]},
                )
            },
        ) as ctx:
            result = self._run(module, callable_, ctx.db)

        assert len(ctx.mocks.upsert_returns) == 1
        immediate_entries, _ = ctx.mocks.upsert_returns[0]
        assert [e["path"] for e in immediate_entries] == [modified_entry["path"]]
        # The scanner's updated metadata is carried through unchanged (metadata update).
        assert immediate_entries[0]["modified_time"] == modified_entry["modified_time"]
        assert immediate_entries[0]["file_size"] == modified_entry["file_size"]
        assert immediate_entries[0]["scanned_at"] == modified_entry["scanned_at"]
        assert result["files_added"] == 0
        assert result["files_moved"] == 0
        # A changed-in-place file keeps its locator: it is never a move candidate and
        # never deleted/recreated, and no chromaprint is computed for it.
        ctx.db.library.move_library_song.assert_not_called()
        ctx.mocks.compute_chromaprint.assert_not_called()
        assert modified_entry["path"] not in _removed_paths(ctx.mocks.remove_deleted)
        assert (STATE_HYDRATED, STATE_NOT_HYDRATED) in [
            call.args[2:4] for call in ctx.mocks.transition_song_state.call_args_list
        ]


@pytest.mark.unit
@pytest.mark.mocked
class TestFolderWalkRetry:
    @pytest.mark.spec("20261221-073410-a-scan-retries-a-failed-folder-read-once")
    def test_folder_retry_then_success_reconciles_folder(self, workflow: tuple[Any, Any]) -> None:
        """Attempt 0 raises but attempt 1 succeeds: the folder walk is retried, the
        folder is reconciled (its missing rows become delete candidates), it is not
        counted failed, and it is not treated as unreconciled."""
        module, callable_ = workflow
        old = _song("/music/flaky/old.flac", "flaky/old.flac", "cp-old")
        with _patched_scan(
            module,
            folders=[_folder("flaky")],
            existing={"flaky": {old.path: _carrier(old)}},
            batches={"/music/flaky": _batch(discovered=set())},
            folder_transient_errors={"/music/flaky": OSError("transient walk failure")},
        ) as ctx:
            result = callable_(ctx.db, _LIBRARY)

        # The walk was attempted twice: first failure, then success.
        assert ctx.mocks.scan_folder_files.call_count == 2
        # Reconciled: the missing row is removed and the folder is not failed.
        assert old.path in _removed_paths(ctx.mocks.remove_deleted)
        assert result["files_failed"] == 0
        assert result["files_removed"] == 1
        assert result["warnings"] == []


def _authorize_source(
    rel_path: str,
    *,
    reconciled: dict[str, frozenset[str]] | None = None,
    unreconciled: set[str] | None = None,
    uninspected: set[str] | None = None,
) -> Any:
    """Drive ``authorize_absent`` the way the workflow's source-presence guard does."""
    return authorize_absent(
        rel_path=rel_path,
        absolute_path=f"/music/{rel_path}",
        reconciled_folders=reconciled or {},
        unreconciled_folders=set(unreconciled or ()),
        vanished_folders=set(),
        uninspected_scope=set(uninspected or ()),
    )


@pytest.mark.unit
@pytest.mark.mocked
class TestCandidateSourcePresent:
    """``authorize_absent`` decides whether a chromaprint candidate may still be a
    relocation origin: only a genuinely absent source qualifies. A source parent
    that is unreconciled or inside an uninspected scope is never absent."""

    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_unreconciled_root_folder_presumes_present_even_when_absent(self) -> None:
        """The root folder ``""`` as an unreconciled path keeps a root-level source
        un-proven-absent regardless of disk state, and a nested source too."""
        assert _authorize_source("track.flac", unreconciled={""}).presence != "absent"
        assert _authorize_source("track.flac").presence != "absent"
        assert _authorize_source("sub/dir/track.flac", unreconciled={""}).presence != "absent"

    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    def test_present_path_is_present_and_absent_path_is_not(self) -> None:
        present = _authorize_source("f1/a.flac", reconciled={"f1": frozenset({"a.flac"})})
        absent = _authorize_source("f1/a.flac", reconciled={"f1": frozenset({"b.flac"})})
        assert present.presence == "present"
        assert absent.presence == "absent"

    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_unreconciled_parent_folder_short_circuits_absent_path(self) -> None:
        fact = _authorize_source(
            "f1/a.flac",
            reconciled={"f1": frozenset({"b.flac"})},
            unreconciled={"f1"},
        )
        assert fact.presence != "absent"

    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_discovery_uninspected_ancestor_blocks_absent_source(self) -> None:
        fact = _authorize_source(
            "bad/sub/a.flac",
            reconciled={"bad/sub": frozenset(), "bad": frozenset({"sub"}), "": frozenset({"bad"})},
            uninspected={"bad"},
        )
        assert fact.presence != "absent"

    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    def test_reconciled_parent_is_not_blocked_by_unrelated_cache_scope(self) -> None:
        fact = _authorize_source(
            "good/a.flac",
            reconciled={"good": frozenset({"b.flac"})},
            unreconciled={"cached"},
            uninspected={"bad"},
        )
        assert fact.presence == "absent"


@pytest.mark.unit
@pytest.mark.mocked
class TestDbCandidateGuardUnreconciledFolders:
    @pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_rejects_match_to_source_in_cached_folder(self) -> None:
        """A chromaprint match whose source lives in an unchanged cached folder must
        not be relocated: the cached folder was not walked, so the source is still
        present and the new file is inserted instead."""
        cached = _song("/music/cached/live.flac", "cached/live.flac", "cp-move")
        new = _entry("/music/f1/new.flac", "f1/new.flac")
        trigger = _song("/music/f1/trigger.flac", "f1/trigger.flac", "cp-trigger")
        with _patched_scan(
            quick_wf,
            folders=[_folder("cached"), _folder("f1")],
            existing={"cached": {cached.path: _carrier(cached)}, "f1": {trigger.path: _carrier(trigger)}},
            batches={"/music/f1": _batch(entries=[new], discovered={new["path"]})},
            cached_folders={"cached": _cached_folder("cached")},
            chromaprint_by_path={new["path"]: "cp-move"},
            db_candidates=[cached],
        ) as ctx:
            result = quick_wf.scan_library_quick_workflow(ctx.db, _LIBRARY)

        ctx.db.library.move_library_song.assert_not_called()
        assert new["path"] in _upsert_paths(ctx.mocks.upsert)
        assert cached.path not in _removed_paths(ctx.mocks.remove_deleted)
        assert result["files_moved"] == 0
        assert result["files_added"] == 1

    @pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_rejects_match_to_source_in_folder_that_failed_walk(self, workflow: tuple[Any, Any]) -> None:
        """A folder whose walk failed after the retry contributes no discoveries, so
        its live rows must be treated as unknown: a match sourced there is not applied
        and the new file is inserted."""
        module, callable_ = workflow
        live = _song("/music/broken/live.flac", "broken/live.flac", "cp-move")
        new = _entry("/music/f1/new.flac", "f1/new.flac")
        trigger = _song("/music/f1/trigger.flac", "f1/trigger.flac", "cp-trigger")
        with _patched_scan(
            module,
            folders=[_folder("broken"), _folder("f1")],
            existing={"broken": {live.path: _carrier(live)}, "f1": {trigger.path: _carrier(trigger)}},
            batches={"/music/f1": _batch(entries=[new], discovered={new["path"]})},
            folder_errors={"/music/broken": OSError("walk failed")},
            chromaprint_by_path={new["path"]: "cp-move"},
            db_candidates=[live],
        ) as ctx:
            result = callable_(ctx.db, _LIBRARY)

        ctx.db.library.move_library_song.assert_not_called()
        assert new["path"] in _upsert_paths(ctx.mocks.upsert)
        assert live.path not in _removed_paths(ctx.mocks.remove_deleted)
        assert result["files_moved"] == 0
        assert result["files_added"] == 1


@pytest.mark.unit
@pytest.mark.mocked
class TestLibraryRootRemap:
    @pytest.mark.spec("20261221-061020-every-library-has-a-unique-immutable-uuid-that-application-locators-use-")
    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    def test_root_remap_rebases_same_locator_with_zero_chromaprint(self, workflow: tuple[Any, Any]) -> None:
        """A library-root/mount remap changes every absolute path while the
        normalized paths (the identities) stay fixed. Each row is rebased in place
        by its unchanged locator: no chromaprint decode, no insert, no deletion."""
        module, callable_ = workflow
        count = 12
        rows = [_song(f"/music/album/track{i}.flac", f"album/track{i}.flac", f"cp-{i}") for i in range(count)]
        entries = [_entry(f"/newroot/album/track{i}.flac", f"album/track{i}.flac") for i in range(count)]
        with _patched_scan(
            module,
            folders=[_folder("album", file_count=count)],
            existing={"album": {row.path: _carrier(row) for row in rows}},
            batches={
                "/music/album": _batch(entries=entries, discovered={e["path"] for e in entries}),
            },
        ) as ctx:
            result = self._run_root_remap(callable_, ctx.db)

        assert ctx.mocks.compute_chromaprint.call_count == 0
        assert ctx.db.library.move_library_song.call_count == count
        for call in ctx.db.library.move_library_song.call_args_list:
            command = call.args[0]
            assert command.song_identity.normalized_path.startswith("album/track")
            assert command.new_path.startswith("/newroot/album/track")
        ctx.mocks.upsert.assert_not_called()
        ctx.mocks.remove_deleted.assert_not_called()
        assert result["files_moved"] == count

    @staticmethod
    def _run_root_remap(callable_: Any, db: MagicMock) -> dict[str, Any]:
        return cast("dict[str, Any]", callable_(db, _LIBRARY))


@pytest.mark.unit
@pytest.mark.mocked
class TestSameLocatorRebaseFallthrough:
    @pytest.mark.spec("20261221-073410-a-discovered-file-whose-stored-row-cannot-be-rebased-in-place-is-added-a")
    def test_rebase_failure_falls_through_to_new_insert(self, workflow: tuple[Any, Any]) -> None:
        """A same-locator entry (unchanged normalized path, changed absolute path)
        whose rebase fails because the source locator is stale/missing must not be
        silently dropped: no move is applied, the file still reaches the deferred
        insert, and it is counted as added."""
        module, callable_ = workflow
        old = _song("/music/f1/old.flac", "f1/old.flac", "cp-old")
        remapped = _entry("/newroot/f1/old.flac", "f1/old.flac")
        with (
            _patched_scan(
                module,
                folders=[_folder("f1")],
                existing={"f1": {old.path: _carrier(old)}},
                batches={"/music/f1": _batch(entries=[remapped], discovered={remapped["path"]})},
                chromaprint_by_path={remapped["path"]: "cp-old"},
            ) as ctx,
            patch.object(module, "relocate_song", return_value=False),
        ):
            result = callable_(ctx.db, _LIBRARY)

        ctx.db.library.move_library_song.assert_not_called()
        assert remapped["path"] in _upsert_paths(ctx.mocks.upsert)
        assert result["files_moved"] == 0
        assert result["files_added"] == 1


@pytest.mark.unit
@pytest.mark.mocked
class TestLiveDuplicate:
    @pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
    def test_live_duplicate_with_identical_chromaprint_inserted_distinct(self, workflow: tuple[Any, Any]) -> None:
        """A chromaprint collision whose source is still present on disk is a live
        duplicate/copy, not a move: the new file is inserted, no move is applied,
        and the live row is never removed."""
        module, callable_ = workflow
        live = _song("/music/f1/live.flac", "f1/live.flac", "cp-dup")
        new = _entry("/music/f1/new.flac", "f1/new.flac")
        with _patched_scan(
            module,
            folders=[_folder("f1")],
            existing={"f1": {live.path: _carrier(live)}},
            batches={"/music/f1": _batch(entries=[new], discovered={new["path"]})},
            db_candidates=[live],
            chromaprint_by_path={new["path"]: "cp-dup"},
            present_paths={live.path, new["path"]},
        ) as ctx:
            result = callable_(ctx.db, _LIBRARY)

        ctx.db.library.move_library_song.assert_not_called()
        assert new["path"] in _upsert_paths(ctx.mocks.upsert)
        assert live.path not in _removed_paths(ctx.mocks.remove_deleted)
        assert result["files_moved"] == 0
        assert result["files_added"] == 1
        assert result["files_removed"] == 0


@pytest.mark.unit
@pytest.mark.mocked
class TestAmbiguousRelocation:
    @pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
    def test_multiple_absent_candidates_do_not_cause_an_arbitrary_move(self, workflow: tuple[Any, Any]) -> None:
        """Two absent rows sharing the new file's chromaprint are ambiguous: no
        arbitrary pick is applied, the new file is inserted, and both stale rows
        are cleaned up."""
        module, callable_ = workflow
        src_a = _song("/music/f1/a.flac", "f1/a.flac", "cp-amb")
        src_b = _song("/music/f1/b.flac", "f1/b.flac", "cp-amb")
        new = _entry("/music/f1/new.flac", "f1/new.flac")
        with _patched_scan(
            module,
            folders=[_folder("f1")],
            existing={"f1": {src_a.path: _carrier(src_a), src_b.path: _carrier(src_b)}},
            batches={"/music/f1": _batch(entries=[new], discovered={new["path"]})},
            db_candidates=[src_a, src_b],
            chromaprint_by_path={new["path"]: "cp-amb"},
        ) as ctx:
            result = callable_(ctx.db, _LIBRARY)

        ctx.db.library.move_library_song.assert_not_called()
        assert new["path"] in _upsert_paths(ctx.mocks.upsert)
        assert {src_a.path, src_b.path} <= _removed_paths(ctx.mocks.remove_deleted)
        assert result["files_moved"] == 0
        assert result["files_added"] == 1


@pytest.mark.unit
@pytest.mark.mocked
class TestTruncatedCandidateWindow:
    @pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
    def test_truncated_window_with_one_visible_absent_candidate_does_not_relocate(
        self, workflow: tuple[Any, Any]
    ) -> None:
        """More than the nominal 50 same-chromaprint rows exist: the visible window
        holds exactly one absent candidate, while the sentinel row hiding another
        absent row sits outside the nominal window. Because the population is
        truncated, no automatic relocation may occur even though exactly one absent
        survivor is visible."""
        module, callable_ = workflow
        visible_absent = _song("/music/f1/visible.flac", "f1/visible.flac", "cp-many")
        visible_live = [
            _song(f"/music/f1/live{i}.flac", f"f1/live{i}.flac", "cp-many") for i in range(_NOMINAL_CANDIDATE_LIMIT - 1)
        ]
        outside_absent = _song("/music/f1/outside.flac", "f1/outside.flac", "cp-many")
        new = _entry("/music/f1/new.flac", "f1/new.flac")
        with _patched_scan(
            module,
            folders=[_folder("f1")],
            existing={"f1": {visible_absent.path: _carrier(visible_absent)}},
            batches={"/music/f1": _batch(entries=[new], discovered={new["path"]})},
            db_candidates=[*visible_live, visible_absent, outside_absent],
            candidates_complete=False,
            chromaprint_by_path={new["path"]: "cp-many"},
            present_paths={c.path for c in visible_live} | {new["path"]},
        ) as ctx:
            result = callable_(ctx.db, _LIBRARY)

        ctx.db.library.move_library_song.assert_not_called()
        assert new["path"] in _upsert_paths(ctx.mocks.upsert)
        assert result["files_moved"] == 0
        assert result["files_added"] == 1


@pytest.mark.unit
@pytest.mark.mocked
class TestDeletionScoping:
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_quick_scan_never_cleans_cache_skipped_folder_rows(self) -> None:
        """A no-op/cache-skipped folder's rows are never deleted, while a changed
        folder's genuinely absent rows are."""
        cached_row = _song("/music/cached/stale.flac", "cached/stale.flac", "cp-cached")
        changed_row = _song("/music/f1/gone.flac", "f1/gone.flac", "cp-gone")
        with _patched_scan(
            quick_wf,
            folders=[_folder("cached"), _folder("f1")],
            existing={
                "cached": {cached_row.path: _carrier(cached_row)},
                "f1": {changed_row.path: _carrier(changed_row)},
            },
            batches={"/music/f1": _batch(discovered=set())},
            cached_folders={"cached": _cached_folder("cached")},
        ) as ctx:
            result = quick_wf.scan_library_quick_workflow(ctx.db, _LIBRARY)

        removed = _removed_paths(ctx.mocks.remove_deleted)
        assert changed_row.path in removed
        assert cached_row.path not in removed
        assert result["files_removed"] == 1

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_full_scan_never_cleans_folder_that_failed_walk(self) -> None:
        """A folder whose walk fails both attempts is unreconciled and stays out of
        the cleanup scope, while a successfully-walked folder's absent rows are
        removed."""
        broken_row = _song("/music/broken/live.flac", "broken/live.flac", "cp-broken")
        changed_row = _song("/music/f1/gone.flac", "f1/gone.flac", "cp-gone")
        with _patched_scan(
            full_wf,
            folders=[_folder("broken"), _folder("f1")],
            existing={
                "broken": {broken_row.path: _carrier(broken_row)},
                "f1": {changed_row.path: _carrier(changed_row)},
            },
            batches={"/music/f1": _batch(discovered=set())},
            folder_errors={"/music/broken": OSError("walk failed")},
        ) as ctx:
            result = full_wf.scan_library_full_workflow(ctx.db, _LIBRARY)

        removed = _removed_paths(ctx.mocks.remove_deleted)
        assert changed_row.path in removed
        assert broken_row.path not in removed
        assert result["files_removed"] == 1

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_reconciled_ancestor_never_cleans_nested_skipped_child_rows(self) -> None:
        """Cleanup reads only the reconciled ancestor's direct members via
        ``get_songs_in_exact_folder``, so a nested descendant folder is never part
        of its lookup. A genuinely-absent row whose own folder is a cache-skipped
        child must not be deleted, while an absent row directly in the reconciled
        ancestor is."""
        child_row = _song("/music/parent/child/stale.flac", "parent/child/stale.flac", "cp-child")
        parent_row = _song("/music/parent/gone.flac", "parent/gone.flac", "cp-parent")
        with _patched_scan(
            quick_wf,
            folders=[_folder("parent"), _folder("parent/child")],
            existing={
                "parent": {parent_row.path: _carrier(parent_row)},
                "parent/child": {child_row.path: _carrier(child_row)},
            },
            batches={"/music/parent": _batch(discovered=set())},
            cached_folders={"parent/child": _cached_folder("parent/child")},
        ) as ctx:
            result = quick_wf.scan_library_quick_workflow(ctx.db, _LIBRARY)

        removed = _removed_paths(ctx.mocks.remove_deleted)
        assert parent_row.path in removed
        assert child_row.path not in removed
        assert result["files_removed"] == 1

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_reconciled_ancestor_never_cleans_nested_failed_child_rows(self) -> None:
        """The same exact-folder ancestor-cleanup scoping holds for a nested child
        whose walk FAILED: cleanup reads only the ancestor's direct members, so the
        nested child's absent row is never read or deleted, while the absent row
        directly in the reconciled ancestor is."""
        child_row = _song("/music/parent/child/stale.flac", "parent/child/stale.flac", "cp-child")
        parent_row = _song("/music/parent/gone.flac", "parent/gone.flac", "cp-parent")
        with _patched_scan(
            full_wf,
            folders=[_folder("parent"), _folder("parent/child")],
            existing={
                "parent": {parent_row.path: _carrier(parent_row)},
                "parent/child": {child_row.path: _carrier(child_row)},
            },
            batches={"/music/parent": _batch(discovered=set())},
            folder_errors={"/music/parent/child": OSError("walk failed")},
        ) as ctx:
            result = full_wf.scan_library_full_workflow(ctx.db, _LIBRARY)

        removed = _removed_paths(ctx.mocks.remove_deleted)
        assert parent_row.path in removed
        assert child_row.path not in removed
        assert result["files_removed"] == 1

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_vanished_folder_absent_rows_are_deleted_by_cleanup(self, workflow: tuple[Any, Any]) -> None:
        """AC3 (``quick = changed + vanished``): a vanished folder's genuinely absent
        persisted row must be removed by the deferred cleanup pass. The vanished
        folder is never walked, so its absence is established only by the loop over
        ``(*reconciled_folder_paths, *vanished_folder_paths)``; if that loop iterated
        only ``reconciled_folder_paths``, ``rel_path="gone"`` would never be visited
        and the phantom row would survive."""
        module, callable_ = workflow
        gone = _song("/music/gone/old.flac", "gone/old.flac", "cp-gone")
        with _patched_scan(
            module,
            folders=[_folder("f1")],
            existing={"gone": {gone.path: _carrier(gone)}, "f1": {}},
            batches={"/music/f1": _batch(discovered=set())},
            db_folder_paths={"gone"},
            present_paths=set(),
        ) as ctx:
            result = callable_(ctx.db, _LIBRARY)

        # Falsifiable regression: dropping ``vanished_folder_paths`` from the cleanup
        # loop at scan_library_quick_wf.py:319 / scan_library_full_wf.py:307 makes
        # this first assertion fail.
        assert gone.path in _removed_paths(ctx.mocks.remove_deleted)
        ctx.db.library.move_library_song.assert_not_called()
        assert result["files_moved"] == 0
        assert result["files_added"] == 0
        assert result["files_removed"] == 1


@pytest.mark.unit
@pytest.mark.mocked
class TestUnreadableFolderReconciliation:
    """An existing folder that cannot be authoritatively read is unreconciled: its
    persisted rows survive, its folder cache state is neither updated nor reconciled,
    and the read failure surfaces in the scan result. Proven through both the
    mocked-caller seam (patched ``scan_folder_files`` raising) and the real-caller
    seam (the real component with a failing ``os.listdir``)."""

    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_unreadable_folder_is_unreconciled_and_preserves_rows(self, workflow: tuple[Any, Any]) -> None:
        module, run = workflow
        song_a = _song("/music/broken/a.flac", "broken/a.flac", "cp-a")
        song_b = _song("/music/broken/b.flac", "broken/b.flac", "cp-b")
        folder = _folder("broken", file_count=2)
        existing = {"broken": {song.path: _carrier(song) for song in (song_a, song_b)}}
        with _patched_scan(
            module,
            folders=[folder],
            existing=existing,
            batches={},
            folder_errors={"/music/broken": OSError("denied")},
        ) as ctx:
            result = run(ctx.db, _LIBRARY)

        assert _removed_paths(ctx.mocks.remove_deleted) == set()
        assert ctx.mocks.save_folder_record.call_args_list == []
        assert result["files_failed"] == 2
        assert any("broken" in warning for warning in result["warnings"])

    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_real_folder_read_failure_is_unreconciled_and_preserves_rows(self, workflow: tuple[Any, Any]) -> None:
        module, run = workflow
        song_a = _song("/music/broken/a.flac", "broken/a.flac", "cp-a")
        song_b = _song("/music/broken/b.flac", "broken/b.flac", "cp-b")
        folder = _folder("broken", file_count=2)
        existing = {"broken": {song.path: _carrier(song) for song in (song_a, song_b)}}
        with _patched_scan(
            module,
            folders=[folder],
            existing=existing,
            batches={},
            real_scan_listdir_errors={"/music/broken": OSError("denied")},
        ) as ctx:
            result = run(ctx.db, _LIBRARY)

        assert _removed_paths(ctx.mocks.remove_deleted) == set()
        assert ctx.mocks.save_folder_record.call_args_list == []
        assert result["files_failed"] == 2
        assert any("broken" in warning for warning in result["warnings"])


@pytest.mark.unit
@pytest.mark.mocked
class TestExactFolderWalkWorkingSet:
    """The per-folder walk AND the deferred cleanup working set are each bounded to
    direct members of exactly one folder. Both use the exact-folder read, so a
    nested descendant subtree is never re-materialized by an ancestor. Genuinely
    untracked parents are recovered only by the full-scan bounded orphan sweep."""

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_parent_scanned_child_cache_skipped_preserves_child_rows(self) -> None:
        """A reconciled parent's working set excludes a cache-skipped child's rows,
        and those child rows stay untouched by cleanup."""
        parent_row = _song("/music/parent/a.flac", "parent/a.flac", "cp-parent")
        child_row = _song("/music/parent/child/b.flac", "parent/child/b.flac", "cp-child")
        with _patched_scan(
            quick_wf,
            folders=[_folder("parent"), _folder("parent/child")],
            existing={
                "parent": {parent_row.path: _carrier(parent_row)},
                "parent/child": {child_row.path: _carrier(child_row)},
            },
            batches={"/music/parent": _batch(discovered={parent_row.path})},
            cached_folders={"parent/child": _cached_folder("parent/child")},
            present_paths={parent_row.path},
        ) as ctx:
            result = quick_wf.scan_library_quick_workflow(ctx.db, _LIBRARY)

        walked = {rel: set(rows) for rel, rows in ctx.mocks.exact_returns}
        assert walked["parent"] == {parent_row.path}
        assert child_row.path not in walked["parent"]
        assert "parent/child" not in {rel for rel, _ in ctx.mocks.exact_returns}
        assert child_row.path not in _removed_paths(ctx.mocks.remove_deleted)
        assert result["folders_skipped"] == 1

    @pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_parent_scanned_child_walk_failed_preserves_child_rows_and_rejects_move(self) -> None:
        """A parent walk succeeds while a nested child walk fails: the child's rows
        stay out of the parent's working set, are preserved by cleanup, and are not
        eligible move sources. The failing child is discovered first, so its
        unreconciled status is established before the parent's move pass runs."""
        child_row = _song("/music/parent/child/b.flac", "parent/child/b.flac", "cp-move")
        new = _entry("/music/parent/new.flac", "parent/new.flac")
        with _patched_scan(
            full_wf,
            folders=[_folder("parent/child"), _folder("parent")],
            existing={
                "parent": {},
                "parent/child": {child_row.path: _carrier(child_row)},
            },
            batches={"/music/parent": _batch(entries=[new], discovered={new["path"]})},
            folder_errors={"/music/parent/child": OSError("walk failed")},
            chromaprint_by_path={new["path"]: "cp-move"},
            db_candidates=[child_row],
        ) as ctx:
            result = full_wf.scan_library_full_workflow(ctx.db, _LIBRARY)

        walked = {rel: set(rows) for rel, rows in ctx.mocks.exact_returns}
        assert walked["parent"] == set()
        assert child_row.path not in walked["parent"]
        ctx.db.library.move_library_song.assert_not_called()
        assert new["path"] in _upsert_paths(ctx.mocks.upsert)
        assert child_row.path not in _removed_paths(ctx.mocks.remove_deleted)
        assert result["files_moved"] == 0

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_nested_reconciled_and_vanished_cleanup_deletes_missing_preserves_others(self) -> None:
        """Exact-folder cleanup deletes genuinely-missing direct members under a
        reconciled ancestor and a vanished folder while preserving a skipped
        child's rows."""
        parent_gone = _song("/music/parent/gone.flac", "parent/gone.flac", "cp-pg")
        child_skipped = _song("/music/parent/child/keep.flac", "parent/child/keep.flac", "cp-child")
        vanished = _song("/music/gone/old.flac", "gone/old.flac", "cp-gone")
        with _patched_scan(
            quick_wf,
            folders=[_folder("parent"), _folder("parent/child")],
            existing={
                "parent": {parent_gone.path: _carrier(parent_gone)},
                "parent/child": {child_skipped.path: _carrier(child_skipped)},
                "gone": {vanished.path: _carrier(vanished)},
            },
            batches={"/music/parent": _batch(discovered=set())},
            cached_folders={"parent/child": _cached_folder("parent/child")},
            db_folder_paths={"gone"},
            present_paths=set(),
        ) as ctx:
            result = quick_wf.scan_library_quick_workflow(ctx.db, _LIBRARY)

        removed = _removed_paths(ctx.mocks.remove_deleted)
        assert parent_gone.path in removed
        assert vanished.path in removed
        assert child_skipped.path not in removed
        assert result["files_removed"] == 2


@pytest.mark.unit
@pytest.mark.mocked
class TestOrphanRecoverySweep:
    """Genuinely-untracked parents are recovered only by the FULL scan's bounded,
    natural-key-paginated sweep; quick scan defers. The sweep holds one page in
    memory and is guarded by the covered set and the discovery-uninspected ancestor check."""

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_full_scan_recovers_stale_song_under_untracked_top_level_folder(self) -> None:
        orphan = _song("/music/untracked/x.flac", "untracked/x.flac", None)
        with _patched_scan(
            full_wf,
            folders=[_folder("scanned")],
            existing={"scanned": {}, "untracked": {orphan.path: _carrier(orphan)}},
            batches={"/music/scanned": _batch(discovered=set())},
            present_paths=set(),
        ) as ctx:
            result = full_wf.scan_library_full_workflow(ctx.db, _LIBRARY)

        assert orphan.path in _removed_paths(ctx.mocks.remove_deleted)
        assert result["files_removed"] == 1

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_full_scan_recovers_stale_song_beneath_audio_less_ancestors(self) -> None:
        deep = _song("/music/untracked/a/b/c/x.flac", "untracked/a/b/c/x.flac", None)
        with _patched_scan(
            full_wf,
            folders=[_folder("scanned")],
            existing={"scanned": {}, "untracked/a/b/c": {deep.path: _carrier(deep)}},
            batches={"/music/scanned": _batch(discovered=set())},
            present_paths=set(),
        ) as ctx:
            result = full_wf.scan_library_full_workflow(ctx.db, _LIBRARY)

        assert deep.path in _removed_paths(ctx.mocks.remove_deleted)
        assert result["files_removed"] == 1

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_folderless_orphan_under_reconciled_ancestor_recovered_by_full_scan(self) -> None:
        """A row under an untracked parent nested beneath a reconciled ancestor is
        no longer surfaced by exact cleanup, but the full-scan sweep recovers it."""
        orphan = _song("/music/parent/orphan/x.flac", "parent/orphan/x.flac", "cp-orphan")
        parent_row = _song("/music/parent/a.flac", "parent/a.flac", "cp-parent")
        with _patched_scan(
            full_wf,
            folders=[_folder("parent")],
            existing={
                "parent": {parent_row.path: _carrier(parent_row)},
                "parent/orphan": {orphan.path: _carrier(orphan)},
            },
            batches={"/music/parent": _batch(discovered={parent_row.path})},
            present_paths={parent_row.path},
        ) as ctx:
            result = full_wf.scan_library_full_workflow(ctx.db, _LIBRARY)

        removed = _removed_paths(ctx.mocks.remove_deleted)
        assert orphan.path in removed
        assert parent_row.path not in removed
        assert result["files_removed"] == 1

    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_full_scan_preserves_nested_row_under_uninspected_root(self) -> None:
        """An uninspected ROOT (``{""}``) preserves a top-level folder's absent row.

        The sweep normally treats an absent row under a genuinely-untracked
        top-level parent as an orphan delete. But when discovery could not inspect
        the library root at all (``uninspected_rel_paths == {""}``), that scope —
        and every descendant, including a top-level parent such as ``rel`` — was
        never authoritatively inspected, so no row may be removed.
        """
        nested = _song("/music/rel/f1.flac", "rel/f1.flac", None)
        with _patched_scan(
            full_wf,
            folders=[_folder("scanned")],
            existing={"scanned": {}, "rel": {nested.path: _carrier(nested)}},
            batches={"/music/scanned": _batch(discovered=set())},
            uninspected_paths={""},
            present_paths=set(),
        ) as ctx:
            result = full_wf.scan_library_full_workflow(ctx.db, _LIBRARY)

        assert _removed_paths(ctx.mocks.remove_deleted) == set()
        ctx.mocks.remove_deleted.assert_not_called()
        assert result["files_removed"] == 0

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_full_scan_recovers_untracked_nested_row_under_failed_folder(self) -> None:
        """An ordinary failed folder protects only its direct rows from cleanup.

        Its untracked descendant is still eligible for full-scan orphan recovery;
        discovery-uninspected ancestry is the separate guard for descendants."""
        nested = _song("/music/failed/untracked/x.flac", "failed/untracked/x.flac", None)
        failed_row = _song("/music/failed/live.flac", "failed/live.flac", None)
        with _patched_scan(
            full_wf,
            folders=[_folder("failed")],
            existing={
                "failed": {failed_row.path: _carrier(failed_row)},
                "failed/untracked": {nested.path: _carrier(nested)},
            },
            batches={},
            folder_errors={"/music/failed": OSError("walk failed")},
            present_paths=set(),
        ) as ctx:
            result = full_wf.scan_library_full_workflow(ctx.db, _LIBRARY)

        removed = _removed_paths(ctx.mocks.remove_deleted)
        assert nested.path in removed
        assert failed_row.path not in removed
        assert result["files_removed"] == 1

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_quick_scan_defers_untracked_parent_recovery_to_full_scan(self) -> None:
        orphan = _song("/music/untracked/x.flac", "untracked/x.flac", None)
        with _patched_scan(
            quick_wf,
            folders=[_folder("scanned")],
            existing={"scanned": {}, "untracked": {orphan.path: _carrier(orphan)}},
            batches={"/music/scanned": _batch(discovered=set())},
            present_paths=set(),
        ) as ctx:
            quick_result = quick_wf.scan_library_quick_workflow(ctx.db, _LIBRARY)
        assert orphan.path not in _removed_paths(ctx.mocks.remove_deleted)
        ctx.mocks.get_songs_page.assert_not_called()
        assert quick_result["files_removed"] == 0

        with _patched_scan(
            full_wf,
            folders=[_folder("scanned")],
            existing={"scanned": {}, "untracked": {orphan.path: _carrier(orphan)}},
            batches={"/music/scanned": _batch(discovered=set())},
            present_paths=set(),
        ) as ctx_full:
            full_result = full_wf.scan_library_full_workflow(ctx_full.db, _LIBRARY)
        assert orphan.path in _removed_paths(ctx_full.mocks.remove_deleted)
        assert full_result["files_removed"] == 1


@pytest.mark.unit
@pytest.mark.mocked
class TestUninspectedDiscoveryScope:
    """Discovery/measurement failures establish ancestry-aware un-inspected scope.

    The affected folder and its descendants are protected from absence decisions:
    they are not marked vanished, cleaned, or removed by orphan recovery. Move
    candidate protection is likewise ancestry-aware: relocation sourcing is
    blocked by the discovery-uninspected guard, so an un-inspected ancestor does
    protect a descendant candidate from relocation sourcing. Only the ordinary
    unreconciled (failed-walk/cache-skip) scope is immediate-parent-only."""

    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_full_scan_preserves_rows_in_folder_that_failed_discovery(self) -> None:
        """A row directly in a folder whose discovery failed is preserved by the
        orphan sweep even when its absolute path is absent."""
        row = _song("/music/bad/x.flac", "bad/x.flac", None)
        with _patched_scan(
            full_wf,
            folders=[_folder("scanned")],
            existing={"scanned": {}, "bad": {row.path: _carrier(row)}},
            batches={"/music/scanned": _batch(discovered=set())},
            uninspected_paths={"bad"},
            present_paths=set(),
        ) as ctx:
            result = full_wf.scan_library_full_workflow(ctx.db, _LIBRARY)

        assert row.path not in _removed_paths(ctx.mocks.remove_deleted)
        assert result["files_removed"] == 0

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_quick_scan_does_not_treat_failed_discovery_folder_as_vanished(self) -> None:
        """A tracked folder that fails discovery is not classified vanished and its
        absent row is preserved by quick-scan cleanup."""
        row = _song("/music/bad/x.flac", "bad/x.flac", None)
        with _patched_scan(
            quick_wf,
            folders=[_folder("f1")],
            existing={"f1": {}, "bad": {row.path: _carrier(row)}},
            batches={"/music/f1": _batch(discovered=set())},
            db_folder_paths={"bad"},
            uninspected_paths={"bad"},
            present_paths=set(),
        ) as ctx:
            result = quick_wf.scan_library_quick_workflow(ctx.db, _LIBRARY)

        assert row.path not in _removed_paths(ctx.mocks.remove_deleted)
        assert result["files_removed"] == 0

    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_full_scan_preserves_descendant_of_uninspected_ancestor(self) -> None:
        """An absent descendant row is preserved by the orphan sweep via the
        ancestry-aware guard; the same ancestry-aware discovery-uninspected
        scope also blocks relocation sourcing."""
        row = _song("/music/bad/sub/x.flac", "bad/sub/x.flac", None)
        with _patched_scan(
            full_wf,
            folders=[_folder("scanned")],
            existing={"scanned": {}, "bad/sub": {row.path: _carrier(row)}},
            batches={"/music/scanned": _batch(discovered=set())},
            uninspected_paths={"bad"},
            present_paths=set(),
        ) as ctx:
            result = full_wf.scan_library_full_workflow(ctx.db, _LIBRARY)

        assert row.path not in _removed_paths(ctx.mocks.remove_deleted)
        assert result["files_removed"] == 0

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_quick_scan_preserves_descendant_of_uninspected_ancestor(self) -> None:
        """A tracked descendant of an uninspected ancestor is excluded from the
        vanished set, so quick-scan cleanup never reads or deletes its rows."""
        row = _song("/music/bad/sub/x.flac", "bad/sub/x.flac", None)
        with _patched_scan(
            quick_wf,
            folders=[_folder("f1")],
            existing={"f1": {}, "bad/sub": {row.path: _carrier(row)}},
            batches={"/music/f1": _batch(discovered=set())},
            db_folder_paths={"bad/sub"},
            uninspected_paths={"bad"},
            present_paths=set(),
        ) as ctx:
            result = quick_wf.scan_library_quick_workflow(ctx.db, _LIBRARY)

        assert row.path not in _removed_paths(ctx.mocks.remove_deleted)
        assert result["files_removed"] == 0

    @pytest.mark.spec("20261221-061020-folder-scan-records-are-stored-per-library-path-and-stale-ones-are-remov")
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_tracked_descendant_of_uninspected_ancestor_preserved_as_stale_folder(self) -> None:
        """The tracked descendant's folder record is preserved rather than deleted as
        stale, because its scope (itself or an ancestor) was not authoritatively
        inspected."""
        with _patched_scan(
            quick_wf,
            folders=[_folder("f1")],
            existing={"f1": {}, "bad/sub": {}},
            batches={"/music/f1": _batch(discovered=set())},
            db_folder_paths={"bad/sub"},
            uninspected_paths={"bad"},
            present_paths=set(),
        ) as ctx:
            quick_wf.scan_library_quick_workflow(ctx.db, _LIBRARY)

        ctx.mocks.cleanup_stale_folders.assert_called_once()
        preserved = set(ctx.mocks.cleanup_stale_folders.call_args.args[2])
        assert "bad/sub" in preserved
        assert "f1" in preserved

    @pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_rejects_match_to_source_in_folder_that_failed_discovery(self, workflow: tuple[Any, Any]) -> None:
        """A folder that failed discovery contributes no discoveries, so its live
        rows are unknown: a match sourced there is not applied and the new file is
        inserted."""
        module, callable_ = workflow
        live = _song("/music/bad/live.flac", "bad/live.flac", "cp-move")
        new = _entry("/music/f1/new.flac", "f1/new.flac")
        trigger = _song("/music/f1/trigger.flac", "f1/trigger.flac", "cp-trigger")
        with _patched_scan(
            module,
            folders=[_folder("bad"), _folder("f1")],
            existing={"bad": {live.path: _carrier(live)}, "f1": {trigger.path: _carrier(trigger)}},
            batches={"/music/f1": _batch(entries=[new], discovered={new["path"]})},
            uninspected_paths={"bad"},
            chromaprint_by_path={new["path"]: "cp-move"},
            db_candidates=[live],
        ) as ctx:
            result = callable_(ctx.db, _LIBRARY)

        ctx.db.library.move_library_song.assert_not_called()
        assert new["path"] in _upsert_paths(ctx.mocks.upsert)
        assert live.path not in _removed_paths(ctx.mocks.remove_deleted)
        assert result["files_moved"] == 0
        assert result["files_added"] == 1

    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_full_scan_does_not_treat_tracked_descendant_of_uninspected_ancestor_as_vanished(self) -> None:
        """A TRACKED descendant of an uninspected ancestor must not be classified
        vanished, so Step 6's exact-folder cleanup never deletes its absent row.

        The descendant's immediate parent (``bad/sub``) is not itself in the
        uninspected set; the uninspected ANCESTOR ``bad`` is only recognized by
        the ancestry-aware ``_scope_uninspected`` guard. The guard protecting this
        row in Step 6 is the ``_scope_uninspected`` filter on
        ``vanished_folder_paths``. Removing that filter makes ``bad/sub`` vanish,
        Step 6 reads its exact-folder rows, and the absent row is deleted — which
        this test would then catch.
        """
        row = _song("/music/bad/sub/x.flac", "bad/sub/x.flac", None)
        with _patched_scan(
            full_wf,
            folders=[_folder("scanned")],
            existing={"scanned": {}, "bad/sub": {row.path: _carrier(row)}},
            batches={"/music/scanned": _batch(discovered=set())},
            db_folder_paths={"bad/sub"},
            uninspected_paths={"bad"},
            present_paths=set(),
        ) as ctx:
            result = full_wf.scan_library_full_workflow(ctx.db, _LIBRARY)

        assert row.path not in _removed_paths(ctx.mocks.remove_deleted)
        assert result["files_removed"] == 0

    @pytest.mark.spec("20261221-061020-folder-scan-records-are-stored-per-library-path-and-stale-ones-are-remov")
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_full_scan_preserves_uninspected_tracked_folder_in_stale_cleanup(self) -> None:
        """Step 7 must pass an uninspected tracked folder into the preserved set.

        ``bad/sub`` is tracked in the DB but absent from discovery, so its scope
        (itself or the uninspected ancestor ``bad``) was not authoritatively
        inspected; its ``library_folders`` record must survive stale cleanup.
        """
        row = _song("/music/bad/sub/x.flac", "bad/sub/x.flac", None)
        with _patched_scan(
            full_wf,
            folders=[_folder("scanned")],
            existing={"scanned": {}, "bad/sub": {row.path: _carrier(row)}},
            batches={"/music/scanned": _batch(discovered=set())},
            db_folder_paths={"bad/sub"},
            uninspected_paths={"bad"},
            present_paths=set(),
        ) as ctx:
            full_wf.scan_library_full_workflow(ctx.db, _LIBRARY)

        ctx.mocks.cleanup_stale_folders.assert_called_once()
        preserved = set(ctx.mocks.cleanup_stale_folders.call_args.args[2])
        assert "bad/sub" in preserved
        assert "scanned" in preserved


@contextmanager
def _real_scan_witness(
    module: Any,
    *,
    root: Path,
    existing: dict[str, dict[str, StateTaggedSong]],
    stat_errors: dict[str, OSError] | None = None,
    db_folder_paths: set[str] | None = None,
    cached_folders: dict[str, LibraryFolder] | None = None,
) -> Iterator[SimpleNamespace]:
    """Drive the REAL discovery + scanner + absence witness for one scan workflow.

    ONLY the ``Database`` boundary (and the scanner's path-resolution helper) is
    mocked, matching the existing harness's mocked DB. ``discover_library_folders``,
    ``scan_folder_files`` and ``authorize_absent`` all run for real; the sole injected
    fault is an ``os.stat`` failure for mapped absolute paths.
    """
    db = MagicMock()
    db.library = MagicMock()
    db.library.count_songs_for_library.return_value = 0
    library = Library(library_uuid=_LIBRARY.library_uuid, name=_LIBRARY.name, root_path=str(root))

    injected = stat_errors or {}
    real_stat = os.stat

    def _stat(path: Any, *args: Any, **kwargs: Any) -> Any:
        if os.fspath(path) in injected:
            raise injected[os.fspath(path)]
        return real_stat(path, *args, **kwargs)

    def _exact_folder_rows(rel: str) -> dict[str, StateTaggedSong]:
        return dict(existing.get(rel, {}))

    def _upsert(_db: Any, _lib: Any, entries: list[dict[str, Any]], *_a: Any) -> list[MagicMock]:
        return [MagicMock() for _ in entries]

    def _songs_page(_library: Any, *, after_normalized_path: str | None, limit: int) -> list[Song]:
        rows = [carrier.candidate.song for folder_map in existing.values() for carrier in folder_map.values()]
        rows.sort(key=lambda song: song.normalized_path)
        if after_normalized_path is not None:
            rows = [song for song in rows if song.normalized_path > after_normalized_path]
        return rows[:limit]

    db.library.list_songs_after_normalized_path.side_effect = _songs_page

    with ExitStack() as stack:
        stack.enter_context(patch.object(module, "resolve_library_for_scan", return_value=library))
        stack.enter_context(patch.object(module, "validate_library_root"))
        stack.enter_context(patch.object(module, "get_folder_rel_paths", return_value=db_folder_paths or set()))
        stack.enter_context(patch.object(module, "get_cached_folders", return_value=cached_folders or {}))
        stack.enter_context(
            patch.object(
                module,
                "get_songs_in_exact_folder",
                side_effect=lambda _db, _lib, rel: _exact_folder_rows(rel),
            )
        )
        mocks_upsert = stack.enter_context(patch.object(module, "upsert_scanned_files", side_effect=_upsert))
        stack.enter_context(patch.object(module, "transition_song_state"))
        mocks_remove = stack.enter_context(
            patch.object(module, "remove_deleted_files", side_effect=lambda _db, _lib, paths: len(paths))
        )
        stack.enter_context(patch.object(module, "save_folder_record"))
        stack.enter_context(patch.object(module, "cleanup_stale_folders"))
        stack.enter_context(patch.object(module, "cleanup_orphaned_tags_workflow"))
        stack.enter_context(patch.object(module, "update_scan_progress"))
        stack.enter_context(patch.object(module, "mark_scan_completed"))
        stack.enter_context(
            patch(f"{scanner_comp.__name__}.build_library_path_in_library", side_effect=_fake_library_path_in_library)
        )
        # No fingerprint can be decoded here (no audio decoder in unit tests): every new file is a miss.
        stack.enter_context(
            patch(f"{_MOVEMENT_MODULE}.compute_chromaprint_and_duration_for_file", return_value=("", None))
        )
        # The fault channel: folder discovery and the per-file scanner share the
        # ``os`` module, so this injects the mount-level stat failure into BOTH.
        stack.enter_context(patch.object(scanner_comp.os, "stat", _stat))
        yield SimpleNamespace(db=db, mocks=SimpleNamespace(remove_deleted=mocks_remove, upsert=mocks_upsert))


@pytest.mark.unit
@pytest.mark.mocked
class TestCorroboratedAbsenceEscalation:
    """DD §15 Q5 escalation: only mount/storage-level per-file facts escalate a folder
    to unreconciled; isolated per-file failures stay per-file and never manufacture
    absence."""

    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_isolated_per_file_failure_does_not_poison_folder(self, workflow: tuple[Any, Any]) -> None:
        module, run = workflow
        dead = _song("/music/f1/dead.flac", "f1/dead.flac", None)
        # An isolated permission-denied stat failure is a per-file fact: the folder is
        # still reconciled, so its genuinely-absent row is removed.
        batch = _batch(
            discovered=set(),
            enumerated={"failed.flac"},
            files_failed=1,
            warnings=["Scan failed: /music/f1/failed.flac - Permission denied"],
        )
        with _patched_scan(
            module,
            folders=[_folder("f1")],
            existing={"f1": {dead.path: _carrier(dead)}},
            batches={"/music/f1": batch},
            present_paths=set(),
        ) as ctx:
            result = run(ctx.db, _LIBRARY)

        assert result["files_failed"] == 1
        assert dead.path in _removed_paths(ctx.mocks.remove_deleted)

    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_mount_level_escalation_removes_nothing_from_folder(self, workflow: tuple[Any, Any]) -> None:
        module, run = workflow
        dead = _song("/music/f1/dead.flac", "f1/dead.flac", None)
        with _patched_scan(
            module,
            folders=[_folder("f1")],
            existing={"f1": {dead.path: _carrier(dead)}},
            batches={},
            folder_errors={"/music/f1": OSError(errno.EIO, "io error")},
        ) as ctx:
            result = run(ctx.db, _LIBRARY)

        assert dead.path not in _removed_paths(ctx.mocks.remove_deleted)
        assert result["files_removed"] == 0
        assert result["files_failed"] >= 1

    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_absent_basename_removed_while_stat_failed_entry_preserved(self, workflow: tuple[Any, Any]) -> None:
        module, run = workflow
        dead = _song("/music/f1/dead.flac", "f1/dead.flac", None)
        failed = _song("/music/f1/failed.flac", "f1/failed.flac", None)
        # The failed entry's name is still in the raw listing, so it cannot be absent
        # even though its metadata stat failed; the truly-absent row is removed.
        with _patched_scan(
            module,
            folders=[_folder("f1")],
            existing={"f1": {dead.path: _carrier(dead), failed.path: _carrier(failed)}},
            batches={"/music/f1": _batch(discovered=set(), enumerated={"failed.flac"})},
            present_paths=set(),
        ) as ctx:
            result = run(ctx.db, _LIBRARY)

        removed = _removed_paths(ctx.mocks.remove_deleted)
        assert dead.path in removed
        assert failed.path not in removed
        assert result["files_removed"] == 1

    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_vanished_folder_rows_removed_via_folder_level_witness(self, workflow: tuple[Any, Any]) -> None:
        module, run = workflow
        row = _song("/music/gone/x.flac", "gone/x.flac", None)
        # ``gone``'s immediate parent is the enumerated root, whose raw names omit it:
        # the folder-level witness authorizes the row's absence without a probe.
        with _patched_scan(
            module,
            folders=[_folder("other")],
            existing={"other": {}, "gone": {row.path: _carrier(row)}},
            batches={"/music/other": _batch(discovered=set())},
            db_folder_paths={"gone"},
            present_paths=set(),
        ) as ctx:
            result = run(ctx.db, _LIBRARY)

        assert row.path in _removed_paths(ctx.mocks.remove_deleted)
        assert result["files_removed"] == 1

    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_row_under_unenumerated_ancestor_is_preserved(self, workflow: tuple[Any, Any]) -> None:
        module, run = workflow
        row = _song("/music/untracked/x.flac", "untracked/x.flac", None)
        with _patched_scan(
            module,
            folders=[_folder("scanned")],
            existing={"scanned": {}, "untracked": {row.path: _carrier(row)}},
            batches={"/music/scanned": _batch(discovered=set())},
            enumerated_entries={},
            present_paths=set(),
        ) as ctx:
            result = run(ctx.db, _LIBRARY)

        assert row.path not in _removed_paths(ctx.mocks.remove_deleted)
        assert result["files_removed"] == 0


@pytest.mark.unit
@pytest.mark.mocked
class TestRealComponentAbsenceCorroboration:
    """Non-mock caller path: REAL ``discover_library_folders``, REAL
    ``scan_folder_files`` and REAL ``authorize_absent`` through both scan workflows.

    ONLY the ``Database`` boundary is mocked (the scan's read/write persistence,
    exactly as the existing harness does) plus the scanner's path-resolution helper;
    the absence witness is set membership over the pass's raw listings, so no
    filesystem probe is required to corroborate. The sole injected fault is a
    mount-level ``os.stat`` failure.
    """

    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_real_file_upserted_and_deleted_row_corroborated_absent(
        self, workflow: tuple[Any, Any], tmp_path: Path
    ) -> None:
        module, run = workflow
        root = tmp_path / "music"
        (root / "f1").mkdir(parents=True)
        (root / "f1" / "song.mp3").write_bytes(b"audio")
        dead = _song(str(root / "f1" / "deleted.mp3"), "f1/deleted.mp3", None)

        with _real_scan_witness(module, root=root, existing={"f1": {dead.path: _carrier(dead)}}) as ctx:
            result = run(ctx.db, _LIBRARY)

        assert str(root / "f1" / "song.mp3") in _upsert_paths(ctx.mocks.upsert)
        assert dead.path in _removed_paths(ctx.mocks.remove_deleted)
        assert result["files_removed"] == 1

    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    def test_mount_level_stat_failure_removes_nothing(self, workflow: tuple[Any, Any], tmp_path: Path) -> None:
        module, run = workflow
        root = tmp_path / "music"
        (root / "f2").mkdir(parents=True)
        target = root / "f2" / "x.mp3"
        target.write_bytes(b"audio")
        row = _song(str(target), "f2/x.mp3", None)

        with _real_scan_witness(
            module,
            root=root,
            existing={"f2": {row.path: _carrier(row)}},
            stat_errors={str(target): OSError(errno.EIO, "io error")},
        ) as ctx:
            result = run(ctx.db, _LIBRARY)

        assert row.path not in _removed_paths(ctx.mocks.remove_deleted)
        assert result["files_removed"] == 0

    @pytest.mark.spec("20261223-194624-a-folder-that-lists-empty-is-not-proof-that-its-songs-are-gone")
    @pytest.mark.parametrize(("seconds_after_record", "removed"), [(60, True), (-60, False)])
    @pytest.mark.proves("Then the folder was emptied, and the scan removes its songs.")
    def test_songs_of_an_empty_folder_go_only_when_it_changed_after_its_last_record(
        self, workflow: tuple[Any, Any], tmp_path: Path, seconds_after_record: int, removed: bool
    ) -> None:
        module, run = workflow
        recorded_s = 1_700_000_000
        root = tmp_path / "music"
        (root / "kept").mkdir(parents=True)
        (root / "kept" / "song.mp3").write_bytes(b"audio")
        empty = root / "Artist" / "Album (2014)"
        empty.mkdir(parents=True)
        os.utime(empty, (recorded_s + seconds_after_record,) * 2)
        rel = "Artist/Album (2014)"
        gone = _song(str(empty / "1.mp3"), f"{rel}/1.mp3", None)

        with _real_scan_witness(
            module,
            root=root,
            existing={rel: {gone.path: _carrier(gone)}},
            db_folder_paths={rel},
            cached_folders={rel: LibraryFolder(path=rel, mtime=recorded_s * 1000, file_count=1)},
        ) as ctx:
            result = run(ctx.db, _LIBRARY)

        assert (gone.path in _removed_paths(ctx.mocks.remove_deleted)) is removed
        assert result["files_removed"] == int(removed)
