"""Tag-write batches: files are written in parallel, accounting is unchanged."""

from __future__ import annotations

import os
import threading
from types import SimpleNamespace
from typing import Any

import pytest

from nomarr.helpers.exceptions import LibraryOperationConflict
from nomarr.helpers.tag_key_mapping import FileTagNames
from nomarr.workflows.processing import reconcile_library_tags_wf as wf


class _Db:
    def __init__(self) -> None:
        self.advanced: list[tuple[str, int, int, int]] = []
        self.library = SimpleNamespace(get_library=lambda library: library, advance_folder_mtime=self._advance)
        self.app = SimpleNamespace(get_calibration_version=lambda: "calibrated")
        self.released = 0
        self._lock = threading.Lock()

    def _advance(self, _library: Any, folder: str, *, expected_mtime: int, file_count: int, new_mtime: int) -> bool:
        self.advanced.append((folder, expected_mtime, file_count, new_mtime))
        return True

    def release_thread_session(self) -> None:
        with self._lock:
            self.released += 1


_LIBRARY = SimpleNamespace(library_uuid="lib-uuid", name="Music", file_write_mode="full", root_path="/no-such-root")


def _candidate(path: str) -> SimpleNamespace:
    return SimpleNamespace(identity=path, song=SimpleNamespace(normalized_path=path))


def _run(
    monkeypatch: pytest.MonkeyPatch, files: list[str], write: Any, library: Any = _LIBRARY
) -> tuple[Any, _Db, list[str], set[str]]:
    db = _Db()
    released_claims: list[str] = []
    monkeypatch.setattr(wf, "claim_files_for_reconciliation", lambda *_a, **_k: [_candidate(f) for f in files])
    monkeypatch.setattr(wf, "count_files_needing_reconciliation", lambda *_a, **_k: 0)
    monkeypatch.setattr(wf, "release_claim", lambda _db, file_key, _worker: released_claims.append(file_key))
    monkeypatch.setattr(wf, "write_file_tags_workflow", lambda **kw: write(kw["file_key"]))
    monkeypatch.setattr(wf, "load_file_tag_names", lambda _db: FileTagNames())
    exclude: set[str] = set()
    result = wf.reconcile_tags_batch(db, library, exclude_locators=exclude, retry_counts={})  # type: ignore[arg-type]
    return result, db, released_claims, exclude


def _ok(_file: str) -> Any:
    return SimpleNamespace(success=True, terminal_outcome="written", outcome=None, fs_fact=None)


# Spec: tag writes on a NAS-backed library are network round trips, so a batch writes
# WRITE_CONCURRENCY files at once. Every write waits at a barrier that only opens when that many run
# at once.
@pytest.mark.spec("20261221-102010-a-tag-reconciliation-batch-writes-up-to-8-files-at-once")
@pytest.mark.unit
@pytest.mark.proves("writes a fixed number of files at once")
def test_a_batch_writes_files_in_parallel(monkeypatch: pytest.MonkeyPatch) -> None:
    barrier = threading.Barrier(wf.WRITE_CONCURRENCY, timeout=5)

    def write(file_key: str) -> Any:
        barrier.wait()
        return _ok(file_key)

    files = [f"{i}.m4a" for i in range(wf.WRITE_CONCURRENCY)]
    result, db, released_claims, _ = _run(monkeypatch, files, write)

    assert (result.processed, result.failed) == (len(files), 0)
    assert released_claims == []
    assert db.released == len(files)  # every pool thread hands its session back


# Spec: parallel writes keep the batch's accounting: a success counts as processed, a failed
# write or an error counts as failed and releases its claim, and an externally modified file
# releases its claim and leaves the run without counting as failed.
@pytest.mark.spec("20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e")
@pytest.mark.spec("20261221-061019-tag-write-reconciliation-uses-bounded-retries-and-reports-partial-comple")
@pytest.mark.unit
@pytest.mark.proves("failed writes release the claim, leave the file eligible for retry")
def test_parallel_batch_keeps_the_accounting(monkeypatch: pytest.MonkeyPatch) -> None:
    def write(file_key: str) -> Any:
        if file_key == "ok.m4a":
            return _ok(file_key)
        if file_key == "fails.m4a":
            return SimpleNamespace(success=False, terminal_outcome=None, outcome="write_failed", fs_fact=None)
        if file_key == "changed.m4a":
            return SimpleNamespace(success=False, terminal_outcome=None, outcome="modified_externally", fs_fact=None)
        raise RuntimeError("boom")

    result, db, released_claims, exclude = _run(
        monkeypatch, ["ok.m4a", "fails.m4a", "changed.m4a", "errors.m4a"], write
    )

    assert (result.processed, result.failed) == (1, 2)
    assert sorted(released_claims) == ["changed.m4a", "errors.m4a", "fails.m4a"]
    assert exclude == {"changed.m4a"}
    assert db.released == 4


# Spec: a lifecycle conflict (e.g. a scan taking the library) still stops the run: it
# propagates out of the batch after the writes already in flight finish, and files not yet
# started are released for a later run.
@pytest.mark.spec("20261222-034800-library-lifecycle-work-is-admitted-through-one-shared-boundary")
@pytest.mark.spec("20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e")
@pytest.mark.unit
@pytest.mark.proves("failed writes release the claim, leave the file eligible for retry")
def test_a_conflict_stops_the_batch(monkeypatch: pytest.MonkeyPatch) -> None:
    def write(file_key: str) -> Any:
        if file_key == "0.m4a":
            raise LibraryOperationConflict("write_tags", scan_state="scanning", tag_write_state="writing")
        return _ok(file_key)

    released_claims: list[str] = []
    monkeypatch.setattr(wf, "release_claim", lambda _db, file_key, _worker: released_claims.append(file_key))
    monkeypatch.setattr(
        wf,
        "claim_files_for_reconciliation",
        lambda *_a, **_k: [_candidate(f"{i}.m4a") for i in range(40)],
    )
    written: list[str] = []

    def counting(file_key: str) -> Any:
        written.append(file_key)
        return write(file_key)

    monkeypatch.setattr(wf, "write_file_tags_workflow", lambda **kw: counting(kw["file_key"]))
    monkeypatch.setattr(wf, "load_file_tag_names", lambda _db: FileTagNames())

    with pytest.raises(LibraryOperationConflict):
        wf.reconcile_tags_batch(_Db(), _LIBRARY, exclude_locators=set(), retry_counts={})  # type: ignore[arg-type]
    # Files never started give their claims back instead of staying claimed.
    assert sorted(set(released_claims)) == sorted({f"{i}.m4a" for i in range(40)} - set(written))


# Spec: our own rename-replace writes must not cost the next quick scan a read of every folder.
@pytest.mark.spec("20261222-071505-a-folder-that-only-nomarr-s-own-tag-writes-changed-keeps-its-quick-scan-")
@pytest.mark.unit
@pytest.mark.proves(
    "Each tag-write batch reads every folder it writes in (mtime and audio file count) before the first write and after the last write in that folder."
)
def test_each_written_folder_moves_its_cache_once_after_its_last_write(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    files = [f"A/{i}.opus" for i in range(5)] + [f"B/{i}.opus" for i in range(3)]
    for rel in files:
        (tmp_path / rel).parent.mkdir(exist_ok=True)
        (tmp_path / rel).write_bytes(b"x")
    for folder in ("A", "B"):
        os.utime(tmp_path / folder, ns=(0, 1_000_000_000))  # a cached-looking mtime, well in the past
    written: list[str] = []
    lock = threading.Lock()

    def write(file_key: str) -> Any:
        target = tmp_path / file_key
        temp = target.with_name(f".{target.name}.nomarr-tmp")
        temp.write_bytes(b"y")
        temp.replace(target)
        with lock:
            written.append(file_key)
        return _ok(file_key)

    library = SimpleNamespace(library_uuid="lib-uuid", name="Music", file_write_mode="full", root_path=str(tmp_path))
    _result, db, _released, _exclude = _run(monkeypatch, files, write, library)

    moved = {folder: (before, count, after) for folder, before, count, after in db.advanced}
    assert sorted(folder for folder, *_ in db.advanced) == ["A", "B"]
    assert moved["A"] == (1000, 5, int((tmp_path / "A").stat().st_mtime * 1000))
    assert moved["B"] == (1000, 3, int((tmp_path / "B").stat().st_mtime * 1000))
    assert len(written) == len(files)


@pytest.mark.spec("20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work")
@pytest.mark.unit
@pytest.mark.proves("No further item is started")
def test_a_stopped_run_starts_no_further_file(monkeypatch: pytest.MonkeyPatch) -> None:
    """Files claimed before the stop are handed back unwritten, not written one by one."""
    db = _Db()
    stop = threading.Event()
    written: list[str] = []
    released_claims: list[str] = []

    def write(**kw: Any) -> Any:
        written.append(kw["file_key"])
        stop.set()  # the stop arrives while the first writes are in flight
        return _ok(kw["file_key"])

    files = [f"{i}.m4a" for i in range(60)]
    monkeypatch.setattr(wf, "claim_files_for_reconciliation", lambda *_a, **_k: [_candidate(f) for f in files])
    monkeypatch.setattr(wf, "count_files_needing_reconciliation", lambda *_a, **_k: 0)
    monkeypatch.setattr(wf, "release_claim", lambda _db, file_key, _worker: released_claims.append(file_key))
    monkeypatch.setattr(wf, "write_file_tags_workflow", write)
    monkeypatch.setattr(wf, "load_file_tag_names", lambda _db: FileTagNames())

    result = wf.reconcile_tags_batch(db, _LIBRARY, exclude_locators=set(), retry_counts={}, stop_event=stop)  # type: ignore[arg-type]

    assert len(written) <= wf.WRITE_CONCURRENCY
    assert result.failed == 0
    assert set(released_claims) == set(files) - set(written)
