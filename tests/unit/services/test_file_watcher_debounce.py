"""The watcher's debounce uses one thread and constant memory however many events arrive.

A Timer thread per filesystem event, with every path kept until a quiet period, does not hold up under a large
copy.
"""

from __future__ import annotations

import threading
import time
from unittest.mock import MagicMock

import pytest

from nomarr.helpers.time_helper import internal_ms
from nomarr.services.file_watcher_svc import FileWatcherService

DEBOUNCE_THREAD = "file-watcher-debounce"


def _watcher(debounce: float = 0.1):
    db = MagicMock()
    db.library.get_library_by_name.side_effect = lambda name: f"library:{name}"
    pipeline = MagicMock()
    return FileWatcherService(db=db, pipeline=pipeline, debounce_seconds=debounce), pipeline


def _wait_for(predicate, timeout: float = 10.0) -> bool:
    deadline = internal_ms().value / 1000 + timeout
    while internal_ms().value / 1000 < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def _debounce_threads() -> int:
    return sum(1 for t in threading.enumerate() if t.name == DEBOUNCE_THREAD)


@pytest.mark.spec("20261223-084721-the-file-watcher-debounces-events-with-one-thread-however-many-events-ar")
@pytest.mark.unit
def test_thousands_of_events_use_one_thread_and_one_scan_per_library() -> None:
    watcher, pipeline = _watcher(debounce=0.3)
    threads_before = threading.active_count()

    for i in range(5000):
        watcher._on_file_change("A" if i % 2 else "B", f"dir/song{i}.mp3")
        assert threading.active_count() <= threads_before + 1

    # Spec: events keep only library ids, not paths or one entry per event.
    assert watcher._pending_libraries == {"A", "B"}
    assert _debounce_threads() <= 1
    assert _wait_for(lambda: pipeline.start_scan.call_count >= 2)
    time.sleep(0.5)

    # Spec: one scan per affected library for the whole burst.
    assert sorted(c.args[0] for c in pipeline.start_scan.call_args_list) == ["library:A", "library:B"]
    # Spec: the debounce thread ends once nothing is pending.
    assert _wait_for(lambda: _debounce_threads() == 0)


@pytest.mark.spec("20261223-084721-the-file-watcher-debounces-events-with-one-thread-however-many-events-ar")
@pytest.mark.unit
def test_an_event_arriving_while_the_scan_starts_is_not_lost() -> None:
    watcher, pipeline = _watcher(debounce=0.05)
    in_scan = threading.Event()
    release = threading.Event()
    calls: list[str] = []

    def start_scan(library) -> None:
        calls.append(library)
        if len(calls) == 1:
            in_scan.set()
            assert release.wait(10)

    pipeline.start_scan.side_effect = start_scan
    watcher._on_file_change("A", "x.mp3")
    assert in_scan.wait(10)

    watcher._on_file_change("A", "y.mp3")  # arrives while the first scan is being started
    release.set()

    # Spec: the late event gets its own scan after a further quiet period.
    assert _wait_for(lambda: len(calls) == 2)
    assert _wait_for(lambda: _debounce_threads() == 0)


@pytest.mark.spec("20261223-084721-the-file-watcher-debounces-events-with-one-thread-however-many-events-ar")
@pytest.mark.unit
def test_no_scan_starts_for_a_library_stopped_during_the_quiet_period() -> None:
    watcher, pipeline = _watcher(debounce=0.2)
    watcher._on_file_change("A", "x.mp3")
    watcher._on_file_change("B", "y.mp3")

    watcher._drop_pending("A")

    # Spec: only the library still watched is scanned.
    assert _wait_for(lambda: pipeline.start_scan.call_count >= 1)
    time.sleep(0.4)
    assert [c.args[0] for c in pipeline.start_scan.call_args_list] == ["library:B"]


@pytest.mark.spec("20261223-084721-the-file-watcher-debounces-events-with-one-thread-however-many-events-ar")
@pytest.mark.unit
def test_a_scan_refused_because_the_library_is_busy_is_tried_again(monkeypatch: pytest.MonkeyPatch) -> None:
    """The changed files may lie behind the running scan; no later event is guaranteed."""
    from nomarr.helpers.exceptions import LibraryAlreadyScanningError, LibraryOperationConflict

    monkeypatch.setattr("nomarr.services.file_watcher_svc.WATCHER_CONFLICT_RETRY_SECONDS", 0.1)
    watcher, pipeline = _watcher(debounce=0.05)
    watcher.observers["A"] = MagicMock()  # a library that is still watched
    pipeline.start_scan.side_effect = [
        LibraryOperationConflict("scan", scan_state="idle", tag_write_state="write_in_progress"),
        LibraryAlreadyScanningError("scan running"),
        None,
    ]

    watcher._on_file_change("A", "x.mp3")

    assert _wait_for(lambda: pipeline.start_scan.call_count == 3)
    assert _wait_for(lambda: _debounce_threads() == 0)


@pytest.mark.spec("20261223-194624-a-library-watcher-retries-a-refused-scan-and-is-restarted-when-it-is-not")
@pytest.mark.unit
def test_a_refused_scan_of_a_library_that_is_no_longer_watched_is_not_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    from nomarr.helpers.exceptions import LibraryOperationConflict

    monkeypatch.setattr("nomarr.services.file_watcher_svc.WATCHER_CONFLICT_RETRY_SECONDS", 0.1)
    watcher, pipeline = _watcher(debounce=0.05)
    pipeline.start_scan.side_effect = LibraryOperationConflict(
        "scan", scan_state="idle", tag_write_state="write_in_progress"
    )

    watcher._on_file_change("A", "x.mp3")  # "A" has no watcher

    assert _wait_for(lambda: pipeline.start_scan.call_count == 1)
    time.sleep(0.4)
    assert pipeline.start_scan.call_count == 1
