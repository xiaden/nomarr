"""The worker service keeps its pool at the size the machine has room for."""

from __future__ import annotations

import itertools
from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.ml.resources.ml_worker_pool_size_comp import USUAL_WORKER
from nomarr.helpers.constants.resource_limits import CUDA_CONTEXT_MB, GPU_BUSY_PERCENT
from nomarr.helpers.constants.text_search import VIBE_BACKFILL_WORKER_ID
from nomarr.helpers.constants.worker_limits import POOL_STEADY_CHECKS
from nomarr.helpers.dataclasses.app_dataclasses import ModelVramLimit, VramPromise
from nomarr.helpers.dto.processing_dto import ProcessorConfig
from nomarr.services.worker_system_svc import WorkerSystemService

if TYPE_CHECKING:
    from collections.abc import Iterator

pytestmark = pytest.mark.unit

_SIZE = "20261223-201016-the-number-of-analysis-workers-is-as-many-as-fit-into-free-ram-gpu-memor"
_STEPS = "20261223-201016-while-songs-are-analysed-the-pool-is-checked-regularly-and-changes-by-on"
_LIMIT = "20261221-073411-a-changed-tagger-worker-count-adds-or-removes-the-difference-while-nomar"
_OPS = "nomarr.services.worker_system_svc.pool_size_ops"
_MAIN = "nomarr.services.worker_system_svc.main"
_pids = itertools.count(100)


class _Worker:
    def __init__(self, index: int) -> None:
        self.worker_id = f"worker:tag:{index}"
        self.pid = next(_pids)
        self.alive = False

    def is_alive(self) -> bool:
        return self.alive

    def start(self) -> None:
        self.alive = True

    def stop(self) -> None:
        self.alive = False

    def join(self, timeout: float) -> None:
        pass


class _Machine:
    """A machine whose workers hold their usual memory (or ``worker_mb`` of the GPU) as soon as they run."""

    def __init__(self) -> None:
        self.worker_mb = USUAL_WORKER.vram_mb
        self.ram_mb = 100_000
        self.gpu_mb = 100_000
        self.other_gpu_mb = 0
        self.gpu_busy = 50
        self.cpu_busy = False
        self.cores = 64
        self.lists_pids = True
        self.service: WorkerSystemService

    def workers(self) -> list[_Worker]:
        return [w for w in self.service._workers if w.is_alive()]  # type: ignore[misc]

    def vram(self) -> dict[str, object]:
        used = self.other_gpu_mb + len(self.workers()) * self.worker_mb
        return {"used_mb": used, "total_mb": self.gpu_mb, "busy_percent": self.gpu_busy, "error": None}

    def by_pid(self) -> dict[int, int]:
        return {w.pid: self.worker_mb for w in self.workers()} if self.lists_pids else {}


@pytest.fixture
def machine() -> Iterator[_Machine]:
    m = _Machine()
    config = ProcessorConfig(
        models_dir="/mock/models",
        min_duration_s=30,
        allow_short=False,
        batch_size=11,
        namespace="nom",
        version_tag_key="nom_version",
        tagger_version="test",
    )
    m.service = WorkerSystemService(db=MagicMock(), processor_config=config, pipeline_svc=MagicMock())
    m.service.db.app.list_vram_promises.return_value = []  # type: ignore[attr-defined]
    m.service.db.app.list_model_vram_limits.return_value = []  # type: ignore[attr-defined]
    with (
        patch(f"{_OPS}.machine") as readings,
        patch(f"{_MAIN}.check_nvidia_gpu_capability", return_value=True),
        patch(f"{_MAIN}.cleanup_stale_claims", return_value=0),
        patch(f"{_MAIN}.release_claims_for_worker"),
        patch(f"{_MAIN}.release_worker_promises"),
        patch(f"{_MAIN}.create_discovery_worker", side_effect=lambda worker_index, **_: _Worker(worker_index)),
        patch(f"{_MAIN}.time.sleep"),
        patch.object(m.service, "_start_pool_checks"),
    ):
        readings.check_nvidia_gpu_capability.return_value = True
        readings.get_available_ram_mb.side_effect = lambda: m.ram_mb
        readings.get_vram_usage_mb.side_effect = m.vram
        readings.get_vram_by_pid_mb.side_effect = m.by_pid
        readings.get_process_ram_mb.return_value = USUAL_WORKER.ram_mb
        readings.get_cpu_cores.side_effect = lambda: m.cores
        readings.is_cpu_busy.side_effect = lambda: m.cpu_busy
        yield m


def _gpu_for(workers: int) -> int:
    return int((workers * USUAL_WORKER.vram_mb + 100) / 0.9)


def _check(machine: _Machine, times: int = POOL_STEADY_CHECKS) -> int:
    for _ in range(times):
        machine.service.check_pool_size()
    return machine.service.get_worker_count()


@pytest.mark.spec(_SIZE)
def test_a_start_fills_the_gpu_and_the_status_says_what_set_the_size(machine: _Machine) -> None:
    machine.gpu_mb = _gpu_for(3)
    machine.service.start_all_workers()
    status = machine.service.get_workers_status()
    assert (status["worker_count"], status["running"]) == (3, 3)
    assert "GPU memory" in status["size_reason"]


@pytest.mark.spec(_SIZE)
def test_a_configured_number_is_the_most_that_starts(machine: _Machine) -> None:
    machine.service.worker_limit = 2
    machine.service.start_all_workers()
    assert machine.service.get_worker_count() == 2


@pytest.mark.spec(_SIZE)
def test_a_pool_without_ram_starts_later_when_there_is_some(machine: _Machine) -> None:
    machine.ram_mb = 100
    machine.service.start_all_workers()
    assert machine.service.get_worker_count() == 0
    assert machine.service.is_running() is True  # started, and waiting for room
    machine.ram_mb = 100_000
    assert _check(machine) == 1


@pytest.mark.spec(_SIZE)
def test_the_backfill_does_not_keep_workers_from_starting(machine: _Machine) -> None:
    """It holds the memory of one worker and leaves as soon as songs are analysed."""
    machine.gpu_mb = _gpu_for(2)
    machine.other_gpu_mb = USUAL_WORKER.vram_mb
    promise = VramPromise(VIBE_BACKFILL_WORKER_ID, 7, "vibe.onnx", USUAL_WORKER.vram_mb - CUDA_CONTEXT_MB, 0, 0)
    machine.service.db.app.list_vram_promises.return_value = [promise]  # type: ignore[attr-defined]
    machine.service.start_all_workers()
    assert machine.service.get_worker_count() == 2


@pytest.mark.spec(_STEPS)
def test_room_that_lasts_adds_one_worker_at_a_time(machine: _Machine) -> None:
    machine.gpu_mb = _gpu_for(1)
    machine.service.start_all_workers()
    machine.gpu_mb = _gpu_for(3)
    assert _check(machine, POOL_STEADY_CHECKS - 1) == 1
    assert _check(machine, 1) == 2
    assert _check(machine) == 3
    assert _check(machine) == 3


def _promise(machine: _Machine, promised_mb: float) -> None:
    """Every running worker has promises of *promised_mb* and holds them with its CUDA context."""
    machine.worker_mb = int(promised_mb) + CUDA_CONTEXT_MB
    machine.service.db.app.list_vram_promises.side_effect = lambda: [  # type: ignore[attr-defined]
        VramPromise(w.worker_id, w.pid, "a.onnx", promised_mb, 0, 0) for w in machine.workers()
    ]


@pytest.mark.spec(_SIZE)
def test_workers_that_settled_below_the_usual_need_make_room_for_more(machine: _Machine) -> None:
    machine.gpu_mb = _gpu_for(2)
    machine.service.start_all_workers()
    assert machine.service.get_worker_count() == 2
    _promise(machine, 1000)
    assert _check(machine, POOL_STEADY_CHECKS - 1) == 2
    assert _check(machine, 20) == (2 * USUAL_WORKER.vram_mb + 100) // (1000 + CUDA_CONTEXT_MB)
    assert _check(machine, 20) == 4  # and it stays there: no worker is removed again


@pytest.mark.spec(_SIZE)
def test_a_worker_whose_promises_still_grow_is_counted_with_the_usual_need(machine: _Machine) -> None:
    machine.gpu_mb = _gpu_for(2)
    machine.service.start_all_workers()
    for step in range(10):
        _promise(machine, 200 + step)
        assert _check(machine, POOL_STEADY_CHECKS - 1) == 2


@pytest.mark.spec(_SIZE)
def test_a_worker_with_models_on_the_cpu_does_not_make_the_need_look_small(machine: _Machine) -> None:
    """Its promises leave out the model that found no room; the stored limit of that model still counts."""
    machine.gpu_mb = _gpu_for(2)
    machine.service.start_all_workers()
    _promise(machine, 100)
    limit = ModelVramLimit("big.onnx", (2 * USUAL_WORKER.vram_mb) * 1024 * 1024)
    machine.service.db.app.list_model_vram_limits.return_value = [limit]  # type: ignore[attr-defined]
    assert _check(machine, 20) == 2


@pytest.mark.spec(_STEPS)
def test_room_that_comes_and_goes_changes_nothing(machine: _Machine) -> None:
    machine.gpu_mb = _gpu_for(1)
    machine.service.start_all_workers()
    for _ in range(3):
        machine.gpu_mb = _gpu_for(2)
        _check(machine, POOL_STEADY_CHECKS - 1)
        machine.gpu_mb = _gpu_for(1)
        assert _check(machine, 1) == 1


@pytest.mark.spec(_STEPS)
@pytest.mark.parametrize("reason", ["gpu busy", "cpu busy", "a worker is idle", "a worker is dead"])
def test_no_worker_is_added_when_it_would_not_help(machine: _Machine, reason: str) -> None:
    machine.gpu_mb = _gpu_for(2)
    machine.service.start_all_workers()
    machine.gpu_mb = _gpu_for(5)
    first = machine.service._workers[0]
    if reason == "gpu busy":
        machine.gpu_busy = GPU_BUSY_PERCENT
    elif reason == "cpu busy":
        machine.cpu_busy = True
    elif reason == "a worker is idle":
        machine.service._idle_workers[first.worker_id] = first
    else:
        first.stop()
    assert _check(machine) == 2


def _fail_for_good(machine: _Machine, position: int) -> None:
    worker = machine.service._workers[position]
    worker.stop()
    with patch("nomarr.services.worker_system_svc.worker_death_ops.should_restart_worker") as decide:
        decide.return_value.action = "mark_failed"
        machine.service._handle_worker_death(worker.worker_id)


@pytest.mark.spec(_STEPS)
def test_a_worker_that_failed_for_good_does_not_hold_the_others_back(machine: _Machine) -> None:
    """It takes no memory and will not come back, so another one takes its room; it still counts for the limit."""
    machine.gpu_mb = _gpu_for(2)
    machine.service.start_all_workers()
    _fail_for_good(machine, 0)
    assert _check(machine) == 3
    assert len(machine.workers()) == 2
    machine.gpu_mb = _gpu_for(8)
    machine.service.worker_limit = 3
    assert _check(machine) == 3


@pytest.mark.spec(_STEPS)
def test_a_pool_whose_workers_all_failed_for_good_starts_no_more(machine: _Machine) -> None:
    """Whatever kills every worker would kill the next one too; the status shows the failed ones."""
    machine.service.worker_limit = 2
    machine.service.start_all_workers()
    _fail_for_good(machine, 0)
    _fail_for_good(machine, 1)
    machine.service.worker_limit = None
    assert _check(machine) == 2
    assert machine.workers() == []


@pytest.mark.spec(_STEPS)
def test_an_answer_for_a_pool_that_changed_meanwhile_is_not_used(machine: _Machine) -> None:
    """The machine is read without the lock, because nvidia-smi can hang and a stop must not wait for it."""
    machine.gpu_mb = _gpu_for(1)
    machine.service.start_all_workers()
    machine.gpu_mb = _gpu_for(3)
    _check(machine, POOL_STEADY_CHECKS - 1)
    measure = machine.service._measure_pool_size

    def limited_meanwhile() -> object:
        size = measure()
        machine.service.worker_limit = 1
        return size

    with patch.object(machine.service, "_measure_pool_size", side_effect=limited_meanwhile):
        assert _check(machine, 1) == 1


@pytest.mark.spec(_STEPS)
def test_another_program_on_the_gpu_takes_workers_away_down_to_one(machine: _Machine) -> None:
    machine.gpu_mb = _gpu_for(3)
    machine.service.start_all_workers()
    machine.other_gpu_mb = 3 * USUAL_WORKER.vram_mb
    machine.gpu_busy = 100  # a busy GPU holds back new workers only
    assert _check(machine) == 2
    assert _check(machine) == 1
    assert _check(machine) == 1


@pytest.mark.spec(_STEPS)
def test_the_pool_is_left_alone_while_there_is_nothing_to_analyse(machine: _Machine) -> None:
    machine.gpu_mb = _gpu_for(2)
    machine.service.start_all_workers()
    machine.service._idle_workers = {w.worker_id: w for w in machine.service._workers}
    machine.other_gpu_mb = 2 * USUAL_WORKER.vram_mb
    assert _check(machine) == 2


@pytest.mark.spec(_STEPS)
def test_a_stopped_pool_stays_stopped(machine: _Machine) -> None:
    machine.service.start_all_workers()
    machine.service.stop_all_workers()
    assert _check(machine) == 0


@pytest.mark.spec(_LIMIT)
def test_a_new_limit_is_used_at_once_in_both_directions(machine: _Machine) -> None:
    machine.gpu_mb = _gpu_for(4)
    machine.service.start_all_workers()
    machine.service.set_worker_limit(1)
    assert machine.service.get_worker_count() == 1
    machine.service.set_worker_limit(3)
    assert machine.service.get_worker_count() == 3
    machine.service.set_worker_limit(None)
    assert machine.service.get_worker_count() == 4  # what fits


@pytest.mark.spec(_LIMIT)
def test_a_new_limit_does_not_start_a_pool_that_is_stopped(machine: _Machine) -> None:
    machine.service.set_worker_limit(3)
    assert machine.service.get_worker_count() == 0
