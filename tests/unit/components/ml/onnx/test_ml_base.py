"""Tests for ``nomarr.components.ml.onnx.ml_base``."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from nomarr.components.ml.onnx.ml_base import BaseONNXModel, VramFitError
from nomarr.components.ml.onnx.ml_session_comp import CudaUnavailableError


class _ConcreteModel(BaseONNXModel):
    """Minimal concrete subclass for testing the abstract base."""

    def _run(self, inputs: np.ndarray) -> np.ndarray:
        return np.array([[1.0, 2.0]], dtype=np.float32)


@pytest.mark.unit
class TestBaseONNXModelLoadWithWorkerContext:
    @pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
    @patch("nomarr.components.ml.onnx.ml_base.backend_onnx.create_session")
    @patch("nomarr.components.ml.onnx.ml_base._coordinator.register_vram_promise", return_value=True)
    def test_load_gpu_with_worker_context_reads_vram_and_registers_promise(
        self, mock_register: MagicMock, mock_create_session: MagicMock
    ) -> None:
        db = MagicMock()
        db.app.get_model_vram_limit.return_value = 1048576  # 1MB
        ctx = (db, "worker:1")

        mock_session = MagicMock()
        mock_create_session.return_value = mock_session

        model = _ConcreteModel("/models/effnet/model.onnx")
        with patch("nomarr.components.ml.onnx.ml_base._worker_ctx.get_worker_context", return_value=ctx):
            model.load("gpu")

        assert model._device == "gpu"
        mock_register.assert_called_once()
        mock_create_session.assert_called_once_with("/models/effnet/model.onnx", "gpu", 1048576)

    @pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
    @patch("nomarr.components.ml.onnx.ml_base.backend_onnx.create_session")
    @patch("nomarr.components.ml.onnx.ml_base._coordinator.register_vram_promise", return_value=False)
    def test_load_gpu_raises_vram_fit_error_when_coordinator_rejects(
        self, mock_register: MagicMock, mock_create_session: MagicMock
    ) -> None:
        db = MagicMock()
        db.app.get_model_vram_limit.return_value = 1048576
        ctx = (db, "worker:1")

        model = _ConcreteModel("/models/effnet/model.onnx")
        with (
            patch("nomarr.components.ml.onnx.ml_base._worker_ctx.get_worker_context", return_value=ctx),
            pytest.raises(VramFitError, match="rejected GPU placement"),
        ):
            model.load("gpu")

        mock_create_session.assert_not_called()

    @pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
    def test_a_model_that_cannot_run_on_cuda_gives_its_promise_back_and_is_not_tried_again(self) -> None:
        """ONNX Runtime would silently run it on the CPU with the GPU memory still promised."""
        db = MagicMock()
        db.app.get_model_vram_limit.return_value = 1048576
        model = _ConcreteModel("/models/effnet/model.onnx")
        with (
            patch("nomarr.components.ml.onnx.ml_base._worker_ctx.get_worker_context", return_value=(db, "worker:1")),
            patch("nomarr.components.ml.onnx.ml_base._coordinator.register_vram_promise", return_value=True),
            patch("nomarr.components.ml.onnx.ml_base._coordinator.release_vram_promise") as release,
            patch(
                "nomarr.components.ml.onnx.ml_base.backend_onnx.create_session",
                side_effect=CudaUnavailableError("no CUDA here"),
            ),
            pytest.raises(VramFitError, match="cannot run on the GPU"),
        ):
            model.load("gpu")

        release.assert_called_once_with(db, "worker:1", "/models/effnet/model.onnx")
        assert model.spilled is False  # more GPU memory would not help


@pytest.mark.unit
class TestBaseONNXModelUnload:
    @pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
    @patch("nomarr.components.ml.onnx.ml_base._coordinator.release_vram_promise")
    def test_unload_on_gpu_releases_vram_promise(self, mock_release: MagicMock) -> None:
        db = MagicMock()
        ctx = (db, "worker:1")

        model = _ConcreteModel("/models/effnet/model.onnx")
        model._session = MagicMock()
        model._device = "gpu"

        with patch("nomarr.components.ml.onnx.ml_base._worker_ctx.get_worker_context", return_value=ctx):
            model.unload()

        assert model._session is None
        assert model._device is None
        mock_release.assert_called_once_with(db, "worker:1", "/models/effnet/model.onnx")


@pytest.mark.unit
class TestBaseONNXModelRunBfcOom:
    @pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
    def test_bfc_oom_self_heals_and_succeeds_on_second_attempt(self) -> None:
        class FailingOnceModel(BaseONNXModel):
            call_count = 0

            def _run(self, inputs: np.ndarray) -> np.ndarray:
                FailingOnceModel.call_count += 1
                if FailingOnceModel.call_count == 1:
                    raise RuntimeError("Resource exhausted: requested bytes of 1048576")
                return np.array([[42.0]], dtype=np.float32)

        db = MagicMock()
        db.app.get_model_vram_limit.return_value = None  # no stored VRAM limit
        ctx = (db, "worker:1")

        model = FailingOnceModel("/models/effnet/model.onnx")
        model._vram_limit = 500_000
        model._device = "gpu"
        model._session = MagicMock()

        inputs = np.array([[1.0]], dtype=np.float32)

        with (
            patch("nomarr.components.ml.onnx.ml_base._worker_ctx.get_worker_context", return_value=ctx),
            patch(
                "nomarr.components.ml.onnx.ml_base.update_model_vram_from_oom",
                return_value=2097152,
            ) as mock_update,
            patch("nomarr.components.ml.onnx.ml_base.backend_onnx.create_session") as mock_create,
        ):
            mock_create.return_value = MagicMock()
            result = model.run(inputs)

        np.testing.assert_array_equal(result, np.array([[42.0]], dtype=np.float32))
        mock_update.assert_called_once_with(db, "/models/effnet/model.onnx", 500_000, 1048576)
        # The run was retried exactly once, on a freshly created GPU session (unload + load).
        assert FailingOnceModel.call_count == 2
        mock_create.assert_called_once()
        assert mock_create.call_args.args[:2] == ("/models/effnet/model.onnx", "gpu")
        assert model._session is mock_create.return_value


# ---------------------------------------------------------------------------
# GPU placement: start small, grow on the model's own OOM, CPU when the GPU is full
#
# Spec (the maintainer, 2026-11-16): reserve a small space, let the model fail on its own arena cap and retry
# until it settles, so it never OOMs the whole GPU; parts that do not fit fall to CPU. Each case below is one
# rule of that design. ---------------------------------------------------------------------------

_PATH = "/models/effnet/model.onnx"
_BFC = RuntimeError("bfc_arena.cc:358 Available memory of 768 is smaller than requested bytes of 1048576")
_CUDNN_FULL = RuntimeError("CUDNN failure 4000: CUDNN_STATUS_INTERNAL_ERROR ; expr=cudnnCreate(&cudnn_handle_);")


def _ctx(stored: int | None) -> tuple[MagicMock, str]:
    db = MagicMock()
    db.app.get_model_vram_limit.return_value = stored
    return db, "worker:1"


@pytest.mark.unit
class TestGpuPlacementDesign:
    @pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
    @pytest.mark.parametrize("stored", [None, 0])
    def test_an_unsettled_model_loads_with_the_small_reservation_not_uncapped(self, stored: int | None) -> None:
        from nomarr.components.ml.resources.ml_vram_oom_helper_comp import MIN_GPU_RESERVATION_BYTES

        model = _ConcreteModel(_PATH)
        with (
            patch("nomarr.components.ml.onnx.ml_base._worker_ctx.get_worker_context", return_value=_ctx(stored)),
            patch("nomarr.components.ml.onnx.ml_base._coordinator.register_vram_promise", return_value=True) as promise,
            patch("nomarr.components.ml.onnx.ml_base.backend_onnx.create_session") as create,
        ):
            model.load("gpu")

        create.assert_called_once_with(_PATH, "gpu", MIN_GPU_RESERVATION_BYTES)
        assert promise.call_args.args[4] == MIN_GPU_RESERVATION_BYTES / (1024 * 1024)

    @pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
    def test_a_cap_too_small_to_initialise_grows_and_retries(self) -> None:
        from nomarr.components.ml.resources.ml_vram_oom_helper_comp import MIN_GPU_RESERVATION_BYTES

        db, worker = _ctx(None)
        model = _ConcreteModel(_PATH)
        with (
            patch("nomarr.components.ml.onnx.ml_base._worker_ctx.get_worker_context", return_value=(db, worker)),
            patch("nomarr.components.ml.onnx.ml_base._coordinator.register_vram_promise", return_value=True) as promise,
            patch("nomarr.components.ml.onnx.ml_base._coordinator.release_vram_promise") as release,
            patch("nomarr.components.ml.onnx.ml_base.update_model_vram_from_oom", return_value=200_000_000) as grow,
            patch(
                "nomarr.components.ml.onnx.ml_base.backend_onnx.create_session", side_effect=[_BFC, MagicMock()]
            ) as create,
        ):
            model.load("gpu")

        grow.assert_called_once_with(db, _PATH, MIN_GPU_RESERVATION_BYTES, 1048576)
        release.assert_called_once_with(db, worker, _PATH)  # the small promise is returned first
        assert create.call_args_list[-1].args == (_PATH, "gpu", 200_000_000)
        assert promise.call_count == 2
        assert model.device == "gpu"
        assert model.spilled is False

    @pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
    def test_a_full_gpu_at_load_releases_the_promise_and_asks_for_cpu(self) -> None:
        db, worker = _ctx(500_000_000)
        model = _ConcreteModel(_PATH)
        with (
            patch("nomarr.components.ml.onnx.ml_base._worker_ctx.get_worker_context", return_value=(db, worker)),
            patch("nomarr.components.ml.onnx.ml_base._coordinator.register_vram_promise", return_value=True),
            patch("nomarr.components.ml.onnx.ml_base._coordinator.release_vram_promise") as release,
            patch("nomarr.components.ml.onnx.ml_base.backend_onnx.create_session", side_effect=_CUDNN_FULL),
            pytest.raises(VramFitError, match="no room"),
        ):
            model.load("gpu")

        release.assert_called_once_with(db, worker, _PATH)
        db.app.set_model_vram_limit.assert_not_called()  # not this model's cap: do not grow it
        assert model.spilled is True

    @pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
    def test_the_device_setter_puts_a_model_that_does_not_fit_on_cpu(self) -> None:
        model = _ConcreteModel(_PATH)
        with (
            patch("nomarr.components.ml.onnx.ml_base._worker_ctx.get_worker_context", return_value=_ctx(None)),
            patch("nomarr.components.ml.onnx.ml_base._coordinator.register_vram_promise", return_value=False),
            patch("nomarr.components.ml.onnx.ml_base.backend_onnx.create_session") as create,
            pytest.raises(VramFitError),
        ):
            model.device = "gpu"

        assert model.device == "cpu"
        assert model.spilled is True  # worth another try when the GPU has room
        create.assert_called_once_with(_PATH, "cpu", None)

    @pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
    def test_a_full_gpu_during_inference_moves_the_model_to_cpu_and_answers(self) -> None:
        class FullGpuOnce(BaseONNXModel):
            calls = 0

            def _run(self, inputs: np.ndarray) -> np.ndarray:
                FullGpuOnce.calls += 1
                if self._device == "gpu":
                    raise _CUDNN_FULL
                return np.array([[7.0]], dtype=np.float32)

        db, worker = _ctx(500_000_000)
        model = FullGpuOnce(_PATH)
        model._device = "gpu"
        model._session = MagicMock()
        with (
            patch("nomarr.components.ml.onnx.ml_base._worker_ctx.get_worker_context", return_value=(db, worker)),
            patch("nomarr.components.ml.onnx.ml_base._coordinator.release_vram_promise") as release,
            patch("nomarr.components.ml.onnx.ml_base.backend_onnx.create_session") as create,
        ):
            result = model.run(np.zeros((1, 1), dtype=np.float32))

        np.testing.assert_array_equal(result, np.array([[7.0]], dtype=np.float32))
        assert model.device == "cpu"
        assert model.spilled is True
        release.assert_called_once_with(db, worker, _PATH)
        create.assert_called_once_with(_PATH, "cpu", None)
        db.app.set_model_vram_limit.assert_not_called()
