"""The vibe backfill's supervisor: gives way to analysis, survives a crash, retries the GPU, frees the GPU only when the process is gone."""

from __future__ import annotations

import threading
import time
from contextlib import contextmanager
from types import SimpleNamespace
from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest
from vibe_backfill_fakes import Children, FakeChild, wait_until_told_to_stop, work_through

from nomarr.components.ml.text_search.ml_vibe_text_comp import VibeModelFiles
from nomarr.helpers.constants.text_search import (
    VIBE_BACKFILL_STOP_GRACE_SECONDS,
    VIBE_BACKFILL_WORKER_ID,
)
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import SongToEmbed
from nomarr.helpers.time_helper import internal_s
from nomarr.services import text_search_svc
from nomarr.services.text_search_svc import BACKFILL_TASK_ID, TextSearchService
from nomarr.services.workers.vibe_backfill_worker import Final, FinalKind, SongDone
from nomarr.workflows.processing.backfill_vibe_vectors_wf import VibeOutcome

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

SPEC = "20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c"
LIB = LibraryIdentity(library_uuid="2621ebfb-71ff-4168-a812-5342ca310e8c")
FILES = VibeModelFiles(audio="a", text="t", tokenizer="k", config="c", tag="vibe:t")  # type: ignore[arg-type]


def _item(n: int) -> SongToEmbed:
    return SongToEmbed(song=SongIdentity(library=LIB, normalized_path=f"{n}.flac"), path=f"/m/{n}.flac")


class _Analysis:
    """The answer of ``is_analysis_active``, set by the test."""

    def __init__(self) -> None:
        self.active = False

    def __call__(self) -> bool:
        return self.active


def _service(
    pending: list[SongToEmbed], children: Children, analysis: _Analysis | None = None
) -> tuple[TextSearchService, MagicMock, MagicMock]:
    db, bts = MagicMock(), MagicMock()
    db.app.get_text_search_mode.return_value = "on"
    db.ml.count_songs_missing_vector.side_effect = lambda *_: len(pending)
    db.ml.count_songs_missing_vector_among.return_value = 0
    db.app.release_all_for_worker.side_effect = lambda **_k: children.events.append("released") or 0
    service = TextSearchService(
        db, bts, lambda: "models", child_factory=children, is_analysis_active=analysis or _Analysis()
    )
    service._load_mode()
    return service, db, bts


@contextmanager
def _running(service: TextSearchService, *, poll: float = 0.01, quiet: float = 0.0) -> Iterator[threading.Thread]:
    """Run the supervisor on a thread, with quick polling, and make sure it has ended when the block is left."""
    service._backfill.running = True
    with (
        patch.object(TextSearchService, "files", return_value=FILES),
        patch.object(text_search_svc, "VIBE_BACKFILL_POLL_SECONDS", poll),
        patch.object(text_search_svc, "VIBE_BACKFILL_QUIET_SECONDS", quiet),
    ):
        thread = threading.Thread(target=service._run_backfill, daemon=True)
        thread.start()
        try:
            yield thread
        finally:
            service._stop.set()
            thread.join(30)
    assert not thread.is_alive()


def _wait(condition: Callable[[], bool], seconds: float = 10.0) -> bool:
    deadline = internal_s().value + seconds
    while internal_s().value < deadline:
        if condition():
            return True
        time.sleep(0.005)
    return False


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_analysis_ends_the_process_the_run_waits_and_then_goes_on_with_its_progress_kept() -> None:
    """While analysis workers have work no process runs and the status says so; afterwards a new one finishes the job."""
    pending = [_item(n) for n in range(6)]
    analysis = _Analysis()

    def two_then_wait(child: FakeChild) -> None:
        for item in pending[:2]:
            pending.remove(item)
            child.send(SongDone(VibeOutcome.MADE, item.path))
        wait_until_told_to_stop(child)

    children = Children(two_then_wait, work_through(pending))
    service, db, _ = _service(pending, children, analysis)
    with _running(service) as thread:
        assert _wait(lambda: service._backfill.done == 2)
        analysis.active = True
        assert _wait(lambda: service._backfill.waiting_for_analysis)
        assert children.started[0].is_alive() is False  # gone before the wait began
        assert service._backfill.running is True
        db.ml.embedding_counts.return_value = SimpleNamespace(cold_count=0, hot_count=0)
        assert service.status()["build"]["waiting_for_analysis"] is True
        time.sleep(0.1)
        assert len(children.started) == 1  # nothing starts while analysis has work
        analysis.active = False
        thread.join(30)
    assert not thread.is_alive()
    assert len(children.started) == 2
    assert children.started[1].skip == set()  # made songs are not missing any more, so nothing needs skipping
    assert (service._backfill.done, service._backfill.total, service._backfill.error) == (6, 6, None)
    assert service._backfill.waiting_for_analysis is False
    assert service._backfill.running is False


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_run_that_starts_while_analysis_has_work_waits_before_starting_any_process() -> None:
    """The wait comes first: no process, and no GPU memory, until the analysis workers are idle."""
    pending = [_item(0)]
    analysis = _Analysis()
    analysis.active = True
    children = Children(work_through(pending))
    service, _, _ = _service(pending, children, analysis)
    with _running(service) as thread:
        assert _wait(lambda: service._backfill.waiting_for_analysis)
        assert children.started == []
        analysis.active = False
        thread.join(30)
    assert len(children.started) == 1
    assert service._backfill.done == 1


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_what_was_found_unreadable_by_an_earlier_process_is_skipped_by_the_next_one() -> None:
    """Skip paths are kept across processes of one run: a song is not tried again after analysis interrupts."""
    pending = [_item(0), _item(1)]
    analysis = _Analysis()

    def one_unreadable_then_wait(child: FakeChild) -> None:
        child.send(SongDone(VibeOutcome.UNREADABLE, "/m/0.flac"))
        child.send(SongDone(VibeOutcome.GONE, "/m/1.flac"))
        wait_until_told_to_stop(child)

    children = Children(one_unreadable_then_wait, work_through([]))
    service, _, _ = _service(pending, children, analysis)
    with _running(service) as thread:
        assert _wait(lambda: service._backfill.skipped == 2)
        analysis.active = True
        assert _wait(lambda: service._backfill.waiting_for_analysis)
        analysis.active = False
        thread.join(30)
    assert children.started[1].skip == {"/m/0.flac", "/m/1.flac"}
    assert set(service._unreadable) == {"/m/0.flac"}  # remembered for a day; the song that was gone is not


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_process_that_crashes_after_making_songs_fails_the_run_and_keeps_the_progress() -> None:
    """Killed by the system after two songs: the count stays, the error says why, and nothing is remembered as unreadable."""
    pending = [_item(n) for n in range(4)]

    def two_then_killed(child: FakeChild) -> None:
        child.send(SongDone(VibeOutcome.MADE, "/m/0.flac"))
        child.send(SongDone(VibeOutcome.UNREADABLE, "/m/1.flac"))
        child.exitcode = -9

    children = Children(two_then_killed)
    service, _, _ = _service(pending, children)
    with _running(service) as thread:
        thread.join(30)
    assert (service._backfill.done, service._backfill.skipped) == (1, 1)
    assert "signal 9" in (service._backfill.error or "")
    assert service._retry.failures == 1
    assert service._unreadable == {}
    assert len(children.started) == 1  # a failed run is not restarted by the supervisor; the retry policy decides


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_after_the_cpu_time_the_process_asks_for_another_and_the_run_goes_on_to_its_end() -> None:
    """The GPU-retry message starts a new process at once; the run is one run with one total."""
    pending = [_item(n) for n in range(5)]

    def three_then_retry(child: FakeChild) -> None:
        for item in pending[:3]:
            pending.remove(item)
            child.send(SongDone(VibeOutcome.MADE, item.path))
        child.send(Final(FinalKind.GPU_RETRY))

    children = Children(three_then_retry, work_through(pending))
    service, db, _ = _service(pending, children)
    with _running(service) as thread:
        thread.join(30)
    assert len(children.started) == 2
    assert (service._backfill.done, service._backfill.total, service._backfill.error) == (5, 5, None)
    assert service._retry.failures == 0
    assert db.ml.count_songs_missing_vector.call_count == 1  # counted once, at the start


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_the_gpu_promise_is_released_only_after_the_process_has_ended() -> None:
    """A released promise must mean free GPU memory: the supervisor releases after the process is gone, never before."""
    pending = [_item(0)]
    children = Children(work_through(pending))
    service, db, _ = _service(pending, children)
    with _running(service) as thread:
        thread.join(30)
    assert children.events == ["child started", "child ended", "released"]
    db.app.release_all_for_worker.assert_called_with(worker_id=VIBE_BACKFILL_WORKER_ID)


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_process_that_does_not_stop_in_time_is_killed_and_only_then_is_its_promise_released() -> None:
    """After the grace time the process is terminated (and killed if need be); the release comes last."""
    pending = [_item(0)]

    def hang_until_killed(child: FakeChild) -> None:
        child.hard_stop.wait(30)

    children = Children(hang_until_killed)
    service, _db, _ = _service(pending, children)
    with patch.object(text_search_svc, "VIBE_BACKFILL_STOP_GRACE_SECONDS", 0.1), _running(service) as thread:
        assert _wait(lambda: len(children.started) == 1)
        service._stop.set()
        thread.join(30)
    assert children.started[0].terminated is True
    assert children.events == ["child started", "child ended", "released"]


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_stop_ends_the_process_inside_its_grace_time_and_the_run_says_it_was_stopped(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The stop event reaches the process; it finishes its song and answers; nobody is killed."""
    pending = [_item(n) for n in range(3)]
    children = Children(wait_until_told_to_stop)
    service, db, _ = _service(pending, children)
    with caplog.at_level("INFO"), _running(service) as thread:
        assert _wait(lambda: len(children.started) == 1)
        service._stop.set()
        thread.join(VIBE_BACKFILL_STOP_GRACE_SECONDS)
    assert not thread.is_alive()
    child = children.started[0]
    assert (child.stop.is_set(), child.terminated, child.killed) == (True, False, False)
    assert "stopped" in caplog.text
    assert "finished" not in caplog.text
    db.ml.index_backbone_embeddings.assert_called_with("vibe")


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_shutdown_waits_for_the_process_longer_than_its_grace_time_but_not_forever() -> None:
    """The application's stop sets the event and waits at most the grace time plus a margin for the task."""
    service, _db, bts = _service([], Children(work_through([])))
    service.stop()
    assert service._stop.is_set()
    task_id, timeout = bts.cancel_and_join.call_args.args
    assert task_id == BACKFILL_TASK_ID
    assert VIBE_BACKFILL_STOP_GRACE_SECONDS < timeout < 60


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_slow_promotion_does_not_stop_the_supervisor_from_giving_way_to_analysis() -> None:
    """The move to the searchable tier runs on its own thread, one at a time; the supervisor keeps reading and yielding."""
    pending = [_item(n) for n in range(6)]
    analysis = _Analysis()
    release = threading.Event()
    running_now = [0]
    most = [0]
    calls = [0]
    lock = threading.Lock()

    def slow_index(_backbone: str) -> None:
        with lock:
            calls[0] += 1
            running_now[0] += 1
            most[0] = max(most[0], running_now[0])
        release.wait(30)
        with lock:
            running_now[0] -= 1

    def four_then_wait(child: FakeChild) -> None:
        for item in pending[:4]:
            pending.remove(item)
            child.send(SongDone(VibeOutcome.MADE, item.path))
        wait_until_told_to_stop(child)

    children = Children(four_then_wait, work_through(pending))
    service, db, _ = _service(pending, children, analysis)
    db.ml.index_backbone_embeddings.side_effect = slow_index
    with patch.object(text_search_svc, "VIBE_BACKFILL_PROMOTE_EVERY", 1), _running(service) as thread:
        assert _wait(lambda: service._backfill.done == 4)
        assert _wait(lambda: calls[0] >= 1)
        analysis.active = True
        assert _wait(lambda: service._backfill.waiting_for_analysis), "the supervisor was held up by the promotion"
        assert most[0] == 1  # four songs made, one promotion at a time
        analysis.active = False
        release.set()
        thread.join(30)
    assert service._backfill.done == 6


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_startup_clears_the_promise_a_crashed_process_left_behind() -> None:
    """A previous crash may have left the backfill's GPU memory promised: the startup check releases it first."""
    service, db, _ = _service([], Children(work_through([])))
    with patch.object(TextSearchService, "files", return_value=FILES):
        service.start_maintenance()
        for thread in threading.enumerate():
            if thread.name == "text-search-startup":
                thread.join(10)
    db.app.release_all_for_worker.assert_called_with(worker_id=VIBE_BACKFILL_WORKER_ID)


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_waiting_for_analysis_drops_as_soon_as_the_wait_ends_not_only_when_the_run_does() -> None:
    """The status must not say "waiting" while a process is making vectors."""
    pending = [_item(n) for n in range(3)]
    analysis = _Analysis()
    analysis.active = True
    children = Children(wait_until_told_to_stop)
    service, _, _ = _service(pending, children, analysis)
    with _running(service):
        assert _wait(lambda: service._backfill.waiting_for_analysis)
        analysis.active = False
        assert _wait(lambda: len(children.started) == 1)
        assert service._backfill.waiting_for_analysis is False
        assert service._backfill.running is True


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_process_is_not_started_again_until_analysis_has_stayed_idle_for_the_quiet_time() -> None:
    """A scan that trickles in a song now and then must not start and end a process on every pause."""
    pending = [_item(n) for n in range(3)]
    analysis = _Analysis()
    children = Children(wait_until_told_to_stop, work_through(pending))
    service, _, _ = _service(pending, children, analysis)
    with _running(service, quiet=0.4) as thread:
        assert _wait(lambda: len(children.started) == 1)
        analysis.active = True
        assert _wait(lambda: service._backfill.waiting_for_analysis)
        analysis.active = False
        time.sleep(0.2)
        analysis.active = True  # a new song arrives inside the quiet time
        time.sleep(0.1)
        analysis.active = False
        time.sleep(0.2)
        assert len(children.started) == 1  # 0.2 s of the 0.4 s since the last song
        assert service._backfill.waiting_for_analysis is True
        thread.join(30)
    assert len(children.started) == 2
    assert service._backfill.done == 3


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_process_that_survives_terminate_is_killed() -> None:
    def ends_only_when_killed(child: FakeChild) -> None:
        while not child.killed:
            time.sleep(0.005)

    children = Children(ends_only_when_killed)
    service, _db, _ = _service([_item(0)], children)
    with patch.object(text_search_svc, "VIBE_BACKFILL_STOP_GRACE_SECONDS", 0.1), _running(service) as thread:
        assert _wait(lambda: len(children.started) == 1)
        service._stop.set()
        thread.join(30)
    assert (children.started[0].terminated, children.started[0].killed) == (True, True)
    assert children.events == ["child started", "child ended", "released"]


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_the_gpu_promise_is_not_released_while_the_process_cannot_be_ended() -> None:
    """A promise released for memory still in use would let analysis overcommit the GPU."""
    release = threading.Event()

    def never_ends(child: FakeChild) -> None:
        release.wait(30)

    children = Children(never_ends)
    service, db, _ = _service([_item(0)], children)
    try:
        with (
            patch.object(text_search_svc, "VIBE_BACKFILL_STOP_GRACE_SECONDS", 0.05),
            patch.object(FakeChild, "join", lambda self, timeout=None: self._thread.join(min(timeout or 0.05, 0.05))),
            _running(service) as thread,
        ):
            assert _wait(lambda: len(children.started) == 1)
            service._stop.set()
            thread.join(30)
        assert "released" not in children.events
        db.app.release_all_for_worker.assert_not_called()
    finally:
        release.set()


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_stopped_process_gets_the_full_grace_time_not_only_the_time_to_leave() -> None:
    """After a stop the process is finishing its song: it may take longer than a process that has said goodbye."""

    def slow_to_finish(child: FakeChild) -> None:
        while not child.stop.is_set():
            time.sleep(0.005)
        time.sleep(0.4)
        child.send(Final(FinalKind.STOPPED))

    children = Children(slow_to_finish)
    service, _db, _ = _service([_item(0)], children)
    with (
        patch.object(text_search_svc, "VIBE_BACKFILL_EXIT_SECONDS", 0.05),
        patch.object(text_search_svc, "VIBE_BACKFILL_STOP_GRACE_SECONDS", 5.0),
        _running(service) as thread,
    ):
        assert _wait(lambda: len(children.started) == 1)
        service._stop.set()
        thread.join(30)
    assert children.started[0].terminated is False
