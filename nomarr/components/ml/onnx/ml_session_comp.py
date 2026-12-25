"""ONNX Runtime inference backend.

Provides session creation with CUDAExecutionProvider / CPUExecutionProvider
selection, and the standard is_available / require / get_version contract
used by the ML component layer.

VRAM budgeting
--------------
Each GPU session accepts an explicit ``vram_limit_bytes`` at creation time.
The value is the model's own limit (``BaseONNXModel.gpu_limit_bytes``). When
not provided, no explicit ``gpu_mem_limit`` is set and ONNX Runtime allocates
as needed.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from nomarr.helpers.constants.resource_limits import ONNX_INTRA_OP_THREADS

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    import onnxruntime as ort

_ort: ort | None = None
try:
    import onnxruntime as _ort_imported

    _ort = _ort_imported
except ImportError:
    pass


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def is_available() -> bool:
    """Return True if onnxruntime is installed and importable."""
    return _ort is not None


def require() -> None:
    """Raise a clear RuntimeError if onnxruntime is not installed.

    Raises:
        RuntimeError: If onnxruntime is not installed.

    """
    if _ort is None:
        msg = "onnxruntime is not installed. Install onnxruntime-gpu for GPU support or onnxruntime for CPU-only."
        raise RuntimeError(msg)


def get_version() -> str:
    """Return the onnxruntime version string, or 'unknown' if not installed."""
    if _ort is None:
        return "unknown"
    return str(_ort.__version__)


class CudaUnavailableError(RuntimeError):
    """A GPU session was asked for and ONNX Runtime cannot run it on CUDA."""


def is_provider_failure(error: BaseException) -> bool:
    """Whether *error* is ONNX Runtime's report that an execution provider failed to run the graph."""
    if _ort is None:
        return False
    from onnxruntime.capi.onnxruntime_pybind11_state import EPFail

    return isinstance(error, EPFail)


def create_session(
    model_path: str,
    device: str = "cpu",
    vram_limit_bytes: int | None = None,
    cuda_options: Mapping[str, object] | None = None,
    intra_op_threads: int = ONNX_INTRA_OP_THREADS,
) -> ort.InferenceSession:
    """Create an ONNX Runtime InferenceSession for the given model file.

    Selects CUDAExecutionProvider when device=="gpu".  Always appends
    CPUExecutionProvider, for the operators CUDA does not run.

    The session's fallback is switched off once it exists: when the provider fails in a run,
    ``run()`` raises instead of moving the session to the CPU on its own.

    When creating a GPU session with *vram_limit_bytes* provided, the CUDA
    provider is given an explicit ``gpu_mem_limit`` equal to that value.
    When not provided, no explicit memory limit is set.

    Args:
        model_path: Absolute path to the .onnx model file.
        device: ``"gpu"`` or ``"cpu"``.  Any other value is treated as ``"cpu"``.
        vram_limit_bytes: Optional explicit GPU memory limit in bytes.  When
            provided and *device* is ``"gpu"``, applied directly as
            ``gpu_mem_limit`` in the CUDA provider options.
        cuda_options: Extra CUDA provider options.
        intra_op_threads: Threads of the session's intra-op pool. With 1 the session has no pool and
            runs in the calling thread.

    Returns:
        A ready-to-use ``onnxruntime.InferenceSession``.

    Raises:
        RuntimeError: If onnxruntime is not installed.
        CudaUnavailableError: If *device* is ``"gpu"`` and CUDA does not run the session. ONNX Runtime
            would silently use the CPU, and the model would keep GPU memory promised for nothing.
        FileNotFoundError: If *model_path* does not exist.

    """
    require()
    assert _ort is not None  # guaranteed by require()

    if not os.path.exists(model_path):
        msg = f"ONNX model file not found: {model_path}"
        raise FileNotFoundError(msg)

    providers: list[str | tuple[str, dict[str, object]]] = []

    if device == "gpu":
        available = _ort.get_available_providers()
        if "CUDAExecutionProvider" not in available:
            msg = f"ONNX Runtime offers no CUDA here (it has {available})"
            raise CudaUnavailableError(msg)
        cuda_opts = {**_build_cuda_provider_options(vram_limit_bytes), **(cuda_options or {})}
        providers.append(("CUDAExecutionProvider", cuda_opts))
        logger.info(
            "[onnx] CUDAExecutionProvider selected for %s (gpu_mem_limit=%s)",
            model_path,
            f"{vram_limit_bytes // (1024 * 1024)}MB" if vram_limit_bytes is not None else "unlimited",
        )

    providers.append("CPUExecutionProvider")

    sess_options = _ort.SessionOptions()
    sess_options.log_severity_level = 2  # WARNING — lets ORT report EP fallbacks
    # Cap thread pools per session.  Head models are tiny (< 1MB) and gain
    # nothing from parallelism; backbone runs on GPU so CPU threads are idle.
    # Without limits, ORT spawns one pool per session x nproc threads, which
    # balloons thread-stack RSS into the gigabytes (nproc x sessions).
    sess_options.intra_op_num_threads = intra_op_threads
    sess_options.inter_op_num_threads = 1

    session: ort.InferenceSession = _ort.InferenceSession(
        model_path,
        sess_options=sess_options,
        providers=providers,
    )
    session.disable_fallback()

    active_providers = session.get_providers()
    logger.info(
        "[onnx] Session ready: %s  providers=%s",
        Path(model_path).name,
        active_providers,
    )
    if device == "gpu" and "CUDAExecutionProvider" not in active_providers:
        msg = (
            f"CUDA did not start for {Path(model_path).name}: "
            f"check that the CUDA and cuDNN versions match onnxruntime-gpu {get_version()}"
        )
        raise CudaUnavailableError(msg)
    return session


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _build_cuda_provider_options(vram_limit_bytes: int | None) -> dict[str, object]:
    """Build CUDA provider options dict.

    With *vram_limit_bytes* the arena is capped and uses ``kSameAsRequested``, so it only
    holds what is currently live. Without it ONNX Runtime's defaults apply.

    Args:
        vram_limit_bytes: Optional explicit GPU memory limit in bytes.

    Returns:
        Dict suitable for ``("CUDAExecutionProvider", opts)``.

    """
    if vram_limit_bytes is None:
        return {}
    return {
        # Don't double the arena on each extension — only take what we need
        "arena_extend_strategy": "kSameAsRequested",
        "gpu_mem_limit": vram_limit_bytes,
    }


# ---------------------------------------------------------------------------
# Batch inference helpers
# (consolidated from ml_inference_comp — consumed by ml_backbone.py / ml_head.py)
# ---------------------------------------------------------------------------

_BACKBONE_BATCH_SIZE = 32
"""Number of mel patches per ONNX forward pass for backbone embedding models.

ONNX Runtime receives all patches as a single batch per call, so unbounded
batch sizes cause linear memory growth with track duration (and OOM for long
tracks). Fixed batches cap peak allocation regardless of input length.
"""


def _run_in_batches(
    predict_fn: Callable[[np.ndarray], np.ndarray],
    inputs: np.ndarray,
    batch_size: int,
) -> np.ndarray:
    """Run predict_fn over inputs in fixed-size batches and vstack results.

    Args:
        predict_fn: Callable accepting [batch, ...] and returning [batch, dim].
        inputs: Full input array, shape [n, ...].
        batch_size: Maximum number of rows per forward pass.

    Returns:
        Concatenated outputs, shape [n, dim].

    """
    all_results: list[np.ndarray] = []
    for i in range(0, inputs.shape[0], batch_size):
        batch = inputs[i : i + batch_size]
        real = batch.shape[0]
        # Pad a short final batch (repeating its last row) so every call has the
        # same shape: ONNX Runtime's CUDA provider caches workspace per input
        # shape, so a new shape per song grows GPU memory. Padded rows are dropped.
        if 0 < real < batch_size:
            batch = np.concatenate([batch, np.repeat(batch[-1:], batch_size - real, axis=0)])
        result = np.asarray(predict_fn(batch), dtype=np.float32)
        if result.ndim == 1:
            result = result.reshape(1, -1)
        all_results.append(result[:real])
    return np.vstack(all_results)
