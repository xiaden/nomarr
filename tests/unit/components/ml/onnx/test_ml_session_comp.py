"""Tests for ``nomarr.components.ml.onnx.ml_session_comp``: sessions never move to the CPU on their own."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest
from onnxruntime.capi.onnxruntime_pybind11_state import EPFail

from nomarr.components.ml.onnx import ml_session_comp

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.spec("20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it")
@pytest.mark.proves("ONNX Runtime's own silent retry on the CPU is switched off")
@pytest.mark.unit
@pytest.mark.parametrize("device", ["cpu", "gpu"])
def test_a_new_session_does_not_retry_on_the_cpu_by_itself(tmp_path: Path, device: str) -> None:
    model = tmp_path / "model.onnx"
    model.write_bytes(b"fake")
    ort = MagicMock()
    ort.get_available_providers.return_value = ["CUDAExecutionProvider", "CPUExecutionProvider"]
    session = ort.InferenceSession.return_value
    session.get_providers.return_value = ["CUDAExecutionProvider", "CPUExecutionProvider"]
    with patch.object(ml_session_comp, "_ort", ort):
        assert ml_session_comp.create_session(str(model), device) is session
    session.disable_fallback.assert_called_once_with()


@pytest.mark.spec("20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it")
@pytest.mark.proves("When the GPU fails during a run, the model moves to the CPU")
@pytest.mark.unit
def test_only_a_failed_execution_provider_counts_as_a_failure_of_the_gpu() -> None:
    assert ml_session_comp.is_provider_failure(EPFail("CUDA failure"))
    assert not ml_session_comp.is_provider_failure(RuntimeError("CUDA failure"))
