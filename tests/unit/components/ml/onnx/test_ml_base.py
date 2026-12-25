"""Tests for ``nomarr.components.ml.onnx.ml_base``: how a model gets, keeps and gives back its GPU memory."""

from __future__ import annotations

import logging
from types import SimpleNamespace
from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from onnxruntime.capi.onnxruntime_pybind11_state import EPFail

from nomarr.components.ml.onnx.ml_base import BaseONNXModel, VramFitError
from nomarr.components.ml.onnx.ml_session_comp import CudaUnavailableError

if TYPE_CHECKING:
    from collections.abc import Iterator

_BASE = "nomarr.components.ml.onnx.ml_base"
_PATH = "/models/effnet/model.onnx"
_MB = 1024 * 1024
_START_MB = 100
_FULL = np.zeros(32, dtype=np.float32)
_SHORT = np.zeros(3, dtype=np.float32)
_ARENA_FULL = RuntimeError(f"bfc_arena.cc:358 Available memory of 768 is smaller than requested bytes of {_MB}")
_EP_FAIL = EPFail("Non-zero status code returned while running FusedConv node: the CUDA execution provider failed")
_GPU_FULL = RuntimeError("CUDNN failure 4000: CUDNN_STATUS_INTERNAL_ERROR ; expr=cudnnCreate(&cudnn_handle_);")


class _Model(BaseONNXModel):
    """Answers with the device it ran on; the errors in ``fail`` come first, None standing for a run that works."""

    def __init__(self) -> None:
        super().__init__(_PATH)
        self.fail: list[Exception | None] = []
        self.ran: list[tuple[str | None, int]] = []

    def _start_limit_mb(self) -> int:
        return _START_MB

    def _full_block(self) -> np.ndarray:
        return _FULL

    def _run(self, inputs: np.ndarray) -> np.ndarray:
        self.ran.append((self.device, len(inputs)))
        error = self.fail.pop(0) if self.fail else None
        if error is not None:
            raise error
        return np.array([self.device])


@pytest.fixture
def gpu() -> Iterator[SimpleNamespace]:
    """A worker on a GPU with room: the mocks of the session factory and of the coordinator."""
    with (
        patch(f"{_BASE}._worker_ctx.get_worker_context", return_value=("db", "worker:1")),
        patch(f"{_BASE}._worker_ctx.get_current_song", return_value="/music/song.flac"),
        patch(f"{_BASE}._coordinator.register_vram_promise", return_value=True) as promise,
        patch(f"{_BASE}._coordinator.release_vram_promise") as release,
        patch(f"{_BASE}.backend_onnx.create_session") as create,
    ):
        yield SimpleNamespace(promise=promise, release=release, create=create)


def _limits(gpu: SimpleNamespace) -> list[int]:
    """The limit in MB of every GPU session created, checked against what was promised."""
    sessions = [call.args[2] / _MB for call in gpu.create.call_args_list if call.args[1] == "gpu"]
    assert sessions == [call.args[4] for call in gpu.promise.call_args_list]
    return sessions


@pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
@pytest.mark.proves("Each model starts with a limit measured for its largest input")
@pytest.mark.unit
def test_a_model_loads_at_its_starting_limit_and_meets_its_largest_need_first(gpu: SimpleNamespace) -> None:
    model = _Model()
    model.load("gpu")
    assert _limits(gpu) == [_START_MB]
    assert model.ran == [("gpu", 32), ("gpu", 32)]
    gpu.release.assert_not_called()


@pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
@pytest.mark.proves("so that a model that does not fit fails then and not in the middle of a song")
@pytest.mark.unit
@pytest.mark.parametrize("at", ["creating the session", "first block", "second block"])
def test_a_model_that_needs_more_on_this_gpu_gets_it_while_loading(gpu: SimpleNamespace, at: str) -> None:
    model = _Model()
    if at == "creating the session":
        gpu.create.side_effect = [_ARENA_FULL, MagicMock(), MagicMock()]
    else:
        model.fail = [_ARENA_FULL] if at == "first block" else [None, _ARENA_FULL]
    model.load("gpu")
    assert _limits(gpu) == [100, 125]
    gpu.release.assert_called_once_with("db", "worker:1", _PATH)  # the smaller promise goes back first
    assert (model.device, model.spilled) == ("gpu", False)
    model.unload()
    model.load("gpu")
    assert _limits(gpu) == [100, 125, 125]  # what it learned lasts


@pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
@pytest.mark.proves("A model that runs out during a song is loaded again with the same limit first")
@pytest.mark.unit
def test_running_out_during_a_song_first_starts_from_clean_memory_at_the_same_limit(
    gpu: SimpleNamespace, caplog: pytest.LogCaptureFixture
) -> None:
    model = _Model()
    model.load("gpu")
    model.fail = [_ARENA_FULL]
    with caplog.at_level(logging.WARNING):
        assert model.run(_SHORT)[0] == "gpu"
    assert _limits(gpu) == [100, 100]
    assert "/music/song.flac" in caplog.text
    assert "(3,)" in caplog.text


@pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
@pytest.mark.proves("the limit is raised only when a newly loaded model runs out")
@pytest.mark.unit
def test_a_block_that_runs_out_of_clean_memory_too_raises_the_limit(
    gpu: SimpleNamespace, caplog: pytest.LogCaptureFixture
) -> None:
    model = _Model()
    model.load("gpu")
    model.fail = [_ARENA_FULL, None, None, _ARENA_FULL]  # the song, two blocks of the new load, the song again
    with caplog.at_level(logging.WARNING):
        assert model.run(_SHORT)[0] == "gpu"
    assert _limits(gpu) == [100, 100, 125]
    assert "needs more than 100 MB for a block of shape (3,) of /music/song.flac" in caplog.text


@pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
@pytest.mark.proves("A worker promises GPU memory before it loads a model")
@pytest.mark.unit
def test_a_model_without_a_promise_is_not_loaded_on_the_gpu(gpu: SimpleNamespace) -> None:
    gpu.promise.return_value = False
    model = _Model()
    with pytest.raises(VramFitError, match="no room"):
        model.load("gpu")
    gpu.create.assert_not_called()
    assert model.spilled is True


@pytest.mark.spec("20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it")
@pytest.mark.proves("A model that does not fit runs on CPU")
@pytest.mark.unit
def test_a_raised_limit_that_finds_no_room_puts_the_model_on_the_cpu(gpu: SimpleNamespace) -> None:
    gpu.promise.side_effect = [True, False]
    model = _Model()
    model.fail = [_ARENA_FULL]
    with pytest.raises(VramFitError):
        model.device = "gpu"
    assert (model.device, model.spilled) == ("cpu", True)


@pytest.mark.spec("20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it")
@pytest.mark.proves("A model that does not fit runs on CPU")
@pytest.mark.unit
def test_a_model_that_cannot_run_on_cuda_gives_its_promise_back_and_is_not_tried_again(gpu: SimpleNamespace) -> None:
    """ONNX Runtime would silently run it on the CPU with the GPU memory still promised."""
    gpu.create.side_effect = CudaUnavailableError("no CUDA here")
    model = _Model()
    with pytest.raises(VramFitError, match="cannot run on the GPU"):
        model.load("gpu")
    gpu.release.assert_called_once_with("db", "worker:1", _PATH)
    assert model.spilled is False  # more GPU memory would not help


@pytest.mark.spec("20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it")
@pytest.mark.proves("A model that does not fit runs on CPU")
@pytest.mark.unit
@pytest.mark.parametrize("at", ["creating the session", "first block"])
def test_a_full_gpu_at_load_gives_the_promise_back_and_raises_no_limit(gpu: SimpleNamespace, at: str) -> None:
    model = _Model()
    if at == "first block":
        model.fail = [_GPU_FULL]
    else:
        gpu.create.side_effect = _GPU_FULL
    with pytest.raises(VramFitError, match="no room"):
        model.load("gpu")
    gpu.release.assert_called_once_with("db", "worker:1", _PATH)
    assert (model.device, model.spilled, model.gpu_limit_bytes) == (None, True, _START_MB * _MB)


@pytest.mark.spec("20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it")
@pytest.mark.proves("A promise is given back whole when its model unloads or fails to load and when its worker ends")
@pytest.mark.unit
def test_unloading_gives_the_promise_back(gpu: SimpleNamespace) -> None:
    model = _Model()
    model.load("gpu")
    model.unload()
    gpu.release.assert_called_once_with("db", "worker:1", _PATH)
    assert (model.device, model._session) == (None, None)


@pytest.mark.spec("20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it")
@pytest.mark.proves("A model that does not fit runs on CPU")
@pytest.mark.unit
def test_a_full_gpu_during_a_song_moves_the_model_to_the_cpu_and_answers(gpu: SimpleNamespace) -> None:
    model = _Model()
    model.load("gpu")
    model.fail = [_GPU_FULL]
    assert model.run(_SHORT)[0] == "cpu"
    assert (model.spilled, model.gpu_limit_bytes) == (True, _START_MB * _MB)
    gpu.release.assert_called_once_with("db", "worker:1", _PATH)
    gpu.create.assert_called_with(_PATH, "cpu", None)


@pytest.mark.spec("20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it")
@pytest.mark.proves("When the GPU fails during a run, the model moves to the CPU")
@pytest.mark.unit
def test_a_failing_gpu_during_a_song_moves_the_model_to_the_cpu_and_answers(gpu: SimpleNamespace) -> None:
    model = _Model()
    model.load("gpu")
    model.fail = [_EP_FAIL]
    assert model.run(_SHORT)[0] == "cpu"
    assert (model.device, model.spilled) == ("cpu", False)  # not for lack of room: it is not tried again for room
    gpu.release.assert_called_once_with("db", "worker:1", _PATH)
    gpu.create.assert_called_with(_PATH, "cpu", None)


@pytest.mark.spec("20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it")
@pytest.mark.proves("or is unloaded when it may run on the GPU only")
@pytest.mark.unit
def test_a_failing_gpu_unloads_a_model_that_may_run_on_the_gpu_only(gpu: SimpleNamespace) -> None:
    model = _Model()
    model.gpu_only = True
    model.load("gpu")
    model.fail = [_EP_FAIL]
    with pytest.raises(EPFail):
        model.run(_SHORT)
    assert (model.device, model._session, model.spilled) == (None, None, False)
    gpu.release.assert_called_once_with("db", "worker:1", _PATH)
    assert all(call.args[1] == "gpu" for call in gpu.create.call_args_list)


@pytest.mark.spec("20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it")
@pytest.mark.proves("When the GPU fails during a run, the model moves to the CPU")
@pytest.mark.unit
def test_a_failing_gpu_at_the_first_block_gives_the_promise_back(gpu: SimpleNamespace) -> None:
    model = _Model()
    model.fail = [_EP_FAIL]
    with pytest.raises(VramFitError, match="cannot run on the GPU"):
        model.device = "gpu"
    gpu.release.assert_called_once_with("db", "worker:1", _PATH)
    assert (model.device, model.spilled) == ("cpu", False)
