"""The vibe backfill process: priority, device choice, the CPU time limit, how it ends, and one real start."""

from __future__ import annotations

import multiprocessing
import os
import time
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.ml.onnx.ml_base import VramFitError
from nomarr.helpers.constants.text_search import (
    VIBE_BACKFILL_DECODE_THREADS_CPU,
    VIBE_BACKFILL_DECODE_THREADS_GPU,
    VIBE_BACKFILL_NICE,
    VIBE_BACKFILL_ONNX_THREADS,
    VIBE_BACKFILL_WORKER_ID,
)
from nomarr.helpers.time_helper import internal_s
from nomarr.services.workers import vibe_backfill_worker as module
from nomarr.services.workers.vibe_backfill_worker import Final, FinalKind, SongDone, VibeBackfillWorker
from nomarr.workflows.processing.backfill_vibe_vectors_wf import VibeOutcome

SPEC = "20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c"


def _worker(stop: Any = None) -> tuple[VibeBackfillWorker, Any]:
    receive, send = multiprocessing.Pipe(duplex=False)
    return VibeBackfillWorker(
        "postgresql://x/y", "models", ["/m/skip.flac"], stop or multiprocessing.Event(), send
    ), receive


def _messages(receive: Any) -> list[Any]:
    found = []
    while receive.poll(0.2):
        found.append(receive.recv())
    return found


class _Model:
    """A stand-in for the audio model: it starts on the device it is loaded on."""

    def __init__(self, *_a: Any) -> None:
        self.device: str | None = None
        self.tag = "vibe:t"
        self.unloaded = False
        self.loads: list[str] = []
        self.fit_error = False

    def load(self, device: str) -> None:
        self.loads.append(device)
        if device == "gpu" and self.fit_error:
            raise VramFitError("no room")
        self.device = device

    def unload(self) -> None:
        self.unloaded = True


def _patched(model: _Model, *, gpu: bool, workflow: Any) -> Any:
    """Everything `_work` reaches for, replaced: the database, the model files and model, the GPU probe, the workflow."""
    from contextlib import ExitStack

    stack = ExitStack()
    for name, value in {
        "Database": MagicMock(),
        "register_worker_context": MagicMock(),
        "release_worker_promises": MagicMock(),
        "find_vibe_model": MagicMock(return_value=SimpleNamespace(audio="a.onnx", tag="vibe:t")),
        "VibeAudioModel": MagicMock(return_value=model),
        "check_nvidia_gpu_capability": MagicMock(return_value=gpu),
        "backfill_vibe_vectors_workflow": workflow,
    }.items():
        stack.enter_context(patch.object(module, name, value))
    return stack


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_the_process_lowers_its_priority_first_and_leaves_with_its_last_message_sent() -> None:
    """Nice before anything else starts; a failure before the work is the last message; the exit skips the join of decode threads."""
    worker, receive = _worker()
    order: list[str] = []
    exits: list[int] = []

    def leave(code: int) -> None:
        exits.append(code)
        raise SystemExit(code)

    with (
        patch.object(module.os, "nice", side_effect=lambda n: order.append(f"nice {n}") or 0),
        patch.object(module, "configure_subprocess_logging", side_effect=lambda: order.append("logging")),
        patch.object(module.setproctitle, "setproctitle"),
        patch.object(module.faulthandler, "enable"),
        patch.object(module, "Database", side_effect=RuntimeError("cannot connect")),
        patch.object(module.os, "_exit", side_effect=leave),
        pytest.raises(SystemExit),
    ):
        worker.run()
    assert order == ["nice 0", f"nice {VIBE_BACKFILL_NICE}", "logging"]  # the first call reads the current value
    assert exits == [1]
    assert _messages(receive) == [Final(FinalKind.FAILED, "cannot connect")]


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_the_nice_value_asked_for_is_the_lowest_priority() -> None:
    """From nice 0 the process asks for 19 more; from a higher value it asks for the rest."""
    worker, _receive = _worker()
    calls: list[int] = []

    def nice(increment: int) -> int:
        calls.append(increment)
        return 5 if increment == 0 else 5 + increment

    with (
        patch.object(module.os, "nice", side_effect=nice),
        patch.object(module, "configure_subprocess_logging"),
        patch.object(module.setproctitle, "setproctitle"),
        patch.object(module.faulthandler, "enable"),
        patch.object(module, "Database", side_effect=RuntimeError("x")),
        patch.object(module.os, "_exit", side_effect=SystemExit),
        pytest.raises(SystemExit),
    ):
        worker.run()
    assert calls == [0, VIBE_BACKFILL_NICE - 5]


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_without_a_gpu_the_model_runs_on_the_cpu_with_one_decode_thread_and_is_not_unloaded() -> None:
    """No GPU: CPU for the whole run, finished at the end, and the model is left for the supervisor's release."""
    model, seen = _Model(), {}

    def workflow(db: Any, m: Any, *, skip: Any, should_stop: Any, report: Any, decode_threads: int) -> None:
        seen.update(skip=skip, threads=decode_threads)
        report(VibeOutcome.MADE, "/m/a.flac")
        assert should_stop() is False

    worker, receive = _worker()
    with _patched(model, gpu=False, workflow=workflow):
        final = worker._work()
        module.VibeAudioModel.assert_called_once_with("a.onnx", "vibe:t", VIBE_BACKFILL_ONNX_THREADS)
        module.register_worker_context.assert_called_once_with(module.Database.return_value, VIBE_BACKFILL_WORKER_ID)
    assert model.loads == ["cpu"]
    assert seen == {"skip": ["/m/skip.flac"], "threads": VIBE_BACKFILL_DECODE_THREADS_CPU}
    assert final == Final(FinalKind.FINISHED)
    assert model.unloaded is False
    assert _messages(receive) == [SongDone(VibeOutcome.MADE, "/m/a.flac")]


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_with_room_on_the_gpu_it_works_there_with_four_decode_threads_and_no_time_limit() -> None:
    """A GPU with room: loaded on it, four decode threads, and the run ends when the songs do."""
    model, seen = _Model(), {}

    def workflow(db: Any, m: Any, *, skip: Any, should_stop: Any, report: Any, decode_threads: int) -> None:
        seen["threads"] = decode_threads

    worker, _ = _worker()
    with _patched(model, gpu=True, workflow=workflow):
        assert worker._work() == Final(FinalKind.FINISHED)
    assert (model.loads, seen["threads"]) == (["gpu"], VIBE_BACKFILL_DECODE_THREADS_GPU)


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_no_room_on_the_gpu_means_cpu_for_the_retry_time_and_then_a_request_to_try_the_gpu_again() -> None:
    """VramFitError: CPU with one decode thread; once the retry time is over the work ends with the GPU-retry message."""
    model = _Model()
    model.fit_error = True
    seen = {}

    def workflow(db: Any, m: Any, *, skip: Any, should_stop: Any, report: Any, decode_threads: int) -> None:
        seen["threads"] = decode_threads
        deadline = internal_s().value + 10
        while not should_stop() and internal_s().value < deadline:
            time.sleep(0.005)

    worker, _ = _worker()
    with _patched(model, gpu=True, workflow=workflow), patch.object(module, "VIBE_BACKFILL_GPU_RETRY_SECONDS", 0.05):
        final = worker._work()
    assert model.loads == ["gpu", "cpu"]
    assert seen["threads"] == VIBE_BACKFILL_DECODE_THREADS_CPU
    assert final == Final(FinalKind.GPU_RETRY)


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_model_that_moves_itself_to_the_cpu_in_the_middle_of_a_run_starts_the_time_limit_too() -> None:
    """The base model class falls back to the CPU when the GPU fills up; on a GPU machine that also ends in a retry."""
    model = _Model()

    def workflow(db: Any, m: Any, *, skip: Any, should_stop: Any, report: Any, decode_threads: int) -> None:
        assert should_stop() is False  # on the GPU: no limit
        m.device = "cpu"  # what BaseONNXModel.run does when the device is full
        deadline = internal_s().value + 10
        while not should_stop() and internal_s().value < deadline:
            time.sleep(0.005)

    worker, _ = _worker()
    with _patched(model, gpu=True, workflow=workflow), patch.object(module, "VIBE_BACKFILL_GPU_RETRY_SECONDS", 0.05):
        assert worker._work() == Final(FinalKind.GPU_RETRY)


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_machine_without_a_gpu_has_no_cpu_time_limit() -> None:
    """On the CPU because there is no GPU, the run is never cut short, however long it goes."""
    model = _Model()

    def workflow(db: Any, m: Any, *, skip: Any, should_stop: Any, report: Any, decode_threads: int) -> None:
        assert should_stop() is False  # the first look would start the clock on a machine with a GPU
        time.sleep(0.1)
        assert should_stop() is False

    worker, _ = _worker()
    with _patched(model, gpu=False, workflow=workflow), patch.object(module, "VIBE_BACKFILL_GPU_RETRY_SECONDS", 0.05):
        assert worker._work() == Final(FinalKind.FINISHED)


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_stop_request_ends_the_work_with_the_stop_message() -> None:
    """The supervisor's stop event reaches the workflow's stop check and the last message says it was stopped."""
    model, stop = _Model(), multiprocessing.Event()

    def workflow(db: Any, m: Any, *, skip: Any, should_stop: Any, report: Any, decode_threads: int) -> None:
        assert should_stop() is False
        stop.set()
        assert should_stop() is True

    worker, _ = _worker(stop)
    with _patched(model, gpu=False, workflow=workflow):
        assert worker._work() == Final(FinalKind.STOPPED)


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_closed_pipe_means_the_application_is_gone_and_ends_the_work() -> None:
    """Sending to a pipe nobody reads from any more is the signal to stop, not an error."""
    model = _Model()
    worker, receive = _worker()
    receive.close()

    def workflow(db: Any, m: Any, *, skip: Any, should_stop: Any, report: Any, decode_threads: int) -> None:
        assert should_stop() is False
        report(VibeOutcome.MADE, "/m/a.flac")  # fails to send
        assert should_stop() is True

    with _patched(model, gpu=False, workflow=workflow):
        assert worker._work() == Final(FinalKind.STOPPED)


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_the_process_ends_its_work_when_the_application_that_started_it_has_died() -> None:
    """A daemon child is not killed when its parent is killed outright: it must notice itself."""
    model = _Model()

    def workflow(db: Any, m: Any, *, skip: Any, should_stop: Any, report: Any, decode_threads: int) -> None:
        assert should_stop() is True

    worker, _ = _worker()
    dead_parent = SimpleNamespace(is_alive=lambda: False)
    with (
        _patched(model, gpu=False, workflow=workflow),
        patch.object(module.multiprocessing, "parent_process", return_value=dead_parent),
    ):
        worker._work()


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_the_process_clears_the_gpu_promises_an_earlier_process_left_before_it_loads_the_model() -> None:
    """A crashed process cannot release its promise; the next one starts clean."""
    worker, _ = _worker()
    with _patched(_Model(), gpu=False, workflow=MagicMock()):
        worker._work()
        module.release_worker_promises.assert_called_once_with(module.Database.return_value, VIBE_BACKFILL_WORKER_ID)


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_missing_model_is_a_failure_a_person_can_read() -> None:
    """The model files are gone: the last message says so."""
    worker, receive = _worker()
    with (
        _patched(_Model(), gpu=False, workflow=MagicMock()),
        patch.object(module, "find_vibe_model", return_value=None),
    ):
        assert worker._work_and_report() == 1
    assert _messages(receive) == [Final(FinalKind.FAILED, "The vibe model is not installed.")]


@pytest.mark.spec(SPEC)
@pytest.mark.unit
@pytest.mark.skipif(not hasattr(os, "nice"), reason="needs a Unix process")
def test_a_really_started_process_sends_its_failure_and_ends_with_exit_code_1() -> None:
    """Started for real with a database address that cannot be parsed: the message arrives and the process is gone."""
    receive, send = multiprocessing.Pipe(duplex=False)
    worker = VibeBackfillWorker("not a database url", "no-models-here", [], multiprocessing.Event(), send)
    worker.start()
    send.close()
    try:
        assert receive.poll(120), "no message arrived from the backfill process"
        message = receive.recv()
        assert isinstance(message, Final)
        assert message.kind is FinalKind.FAILED
        assert message.message
        worker.join(30)
        assert worker.exitcode == 1
    finally:
        if worker.is_alive():
            worker.kill()
            worker.join(5)
