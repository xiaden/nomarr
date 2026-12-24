"""Fixed-shape batching for ONNX inference.

ONNX Runtime's CUDA provider caches workspace per input shape, so GPU memory grows per song until
analysis fails unless every call uses the full batch shape.
"""

from __future__ import annotations

import numpy as np
import pytest

from nomarr.components.ml.onnx.ml_session_comp import _run_in_batches

pytestmark = pytest.mark.unit


@pytest.mark.spec("20261224-131930-every-gpu-model-call-has-the-full-batch-shape")
@pytest.mark.proves("A short final batch of a separate model is therefore filled by repeating its last row")
def test_every_call_has_the_full_batch_shape_and_padding_is_dropped() -> None:
    seen: list[int] = []

    def predict(batch: np.ndarray) -> np.ndarray:
        seen.append(batch.shape[0])
        return batch[:, :1] * 2

    inputs = np.arange(70, dtype=np.float32).reshape(70, 1)
    out = _run_in_batches(predict, inputs, 32)

    assert seen == [32, 32, 32]
    assert np.array_equal(out, inputs * 2)


@pytest.mark.spec("20261224-131930-every-gpu-model-call-has-the-full-batch-shape")
@pytest.mark.proves("A short final batch of a separate model is therefore filled by repeating its last row")
def test_inputs_shorter_than_one_batch_are_padded_too() -> None:
    seen: list[int] = []
    out = _run_in_batches(lambda b: (seen.append(b.shape[0]), b)[1], np.ones((5, 2), dtype=np.float32), 32)
    assert seen == [32] and out.shape == (5, 2)
