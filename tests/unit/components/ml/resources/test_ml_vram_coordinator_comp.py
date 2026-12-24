"""Tests for ``nomarr.components.ml.resources.ml_vram_coordinator_comp``."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.ml.resources import ml_vram_coordinator_comp as coordinator
from nomarr.helpers.constants.resource_limits import CUDA_CONTEXT_MB
from nomarr.helpers.dataclasses.app_dataclasses import VramPromise

if TYPE_CHECKING:
    from collections.abc import Iterator

pytestmark = pytest.mark.unit

_SPEC = "20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram"
_MONITOR = coordinator._resource_monitor


def _promise(pid: int, mb: float) -> VramPromise:
    return VramPromise(
        worker_id=f"w{pid}", pid=pid, model_path=f"{pid}.onnx", promised_mb=mb, total_mb=10_000, used_mb=0
    )


@pytest.fixture
def gpu() -> Iterator[MagicMock]:
    """A 10,000 MB GPU, of which 9,000 MB may be filled. ``used`` and ``by_pid`` set what nvidia-smi says."""
    reading = MagicMock(used=0, by_pid={}, error=None)
    with (
        patch.object(_MONITOR, "reset_telemetry_cache") as reading.reset,
        patch.object(
            _MONITOR,
            "get_vram_usage_mb",
            side_effect=lambda: {
                "used_mb": reading.used,
                "total_mb": 10_000,
                "busy_percent": 0,
                "error": reading.error,
            },
        ),
        patch.object(_MONITOR, "get_vram_by_pid_mb", side_effect=lambda: reading.by_pid),
    ):
        yield reading


def _db(*promises: VramPromise) -> MagicMock:
    """A database that decides and stores in one step, like ``AppDb.promise_vram_if``."""
    db = MagicMock()
    db.app.list_vram_promises.return_value = list(promises)
    db.app.promise_vram_if.side_effect = lambda fits, **_values: fits(list(promises))
    return db


def _register(db: MagicMock, mb: float) -> bool:
    return coordinator.register_vram_promise(db, "worker:1", 999, "model.onnx", mb)


@pytest.mark.spec(_SPEC)
def test_a_promise_is_stored_with_the_reading_it_was_granted_on(gpu: MagicMock) -> None:
    db = _db()
    gpu.used = 1000
    assert _register(db, 512.0) is True
    gpu.reset.assert_called_once_with()  # a cached reading would miss the model loaded just before
    assert db.app.promise_vram_if.call_args.kwargs == {
        "worker_id": "worker:1",
        "pid": 999,
        "model_path": "model.onnx",
        "promised_mb": 512.0,
        "total_mb": 10_000.0,
        "used_mb": 1000.0,
    }


@pytest.mark.spec(_SPEC)
def test_a_gpu_that_cannot_be_read_gets_no_model(gpu: MagicMock) -> None:
    db = _db()
    gpu.error = "nvidia-smi failed"
    assert _register(db, 1.0) is False
    db.app.promise_vram_if.assert_not_called()
    assert coordinator.gpu_has_room(db, 1.0) is False


@pytest.mark.spec(_SPEC)
def test_what_other_programs_use_is_not_free(gpu: MagicMock) -> None:
    """The check counts the GPU memory actually in use."""
    gpu.used = 8000
    assert _register(_db(), 1000.0) is True  # up to the share exactly
    assert _register(_db(), 1001.0) is False


@pytest.mark.spec(_SPEC)
def test_memory_a_process_was_promised_and_does_not_use_yet_is_not_free(gpu: MagicMock) -> None:
    """A worker was promised 3,000 MB and holds 1,000: the rest, and its CUDA context, will still come."""
    gpu.used, gpu.by_pid = 5000, {1: 1000}
    left = 9000 - 5000 - (3000 + CUDA_CONTEXT_MB - 1000)
    db = _db(_promise(1, 2000), _promise(1, 1000))
    assert _register(db, left) is True
    assert _register(db, left + 1) is False


@pytest.mark.spec(_SPEC)
def test_a_promise_that_is_in_use_is_not_counted_twice(gpu: MagicMock) -> None:
    """The worker holds more than it was promised: only what is used counts, not the promise on top of it."""
    gpu.used, gpu.by_pid = 5000, {1: 4000}
    assert _register(_db(_promise(1, 3000)), 4000.0) is True


@pytest.mark.spec(_SPEC)
def test_without_a_process_list_the_smaller_of_both_rooms_counts(gpu: MagicMock) -> None:
    """Older drivers list no processes in a container, so a promise cannot be matched with its use."""
    gpu.used = 2000
    assert _register(_db(_promise(1, 6000)), 3000.0) is True  # 9,000 - 6,000 promised
    assert _register(_db(_promise(1, 6000)), 3001.0) is False
    gpu.used = 8500
    assert _register(_db(_promise(1, 1000)), 501.0) is False  # 9,000 - 8,500 used
