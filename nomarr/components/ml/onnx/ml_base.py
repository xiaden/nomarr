"""Base class for ONNX model session lifecycle management.

All ONNX model wrappers in nomarr inherit from ``BaseONNXModel``, which owns
the ``InferenceSession`` lifecycle. Subclasses derive metadata from the
``.onnx`` path in their ``__init__`` and implement :meth:`run`.
"""

from __future__ import annotations

import logging
import os
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any, ClassVar, Literal

import nomarr.components.ml.resources.ml_vram_coordinator_comp as _coordinator
import nomarr.components.ml.resources.ml_worker_context_comp as _worker_ctx
from nomarr.components.ml.onnx import ml_session_comp as backend_onnx
from nomarr.components.ml.resources.ml_vram_oom_helper_comp import (
    grown_limit,
    is_gpu_resource_error,
    parse_oom_requested_bytes,
)
from nomarr.helpers.constants.resource_limits import OTHER_MODEL_GPU_MB

if TYPE_CHECKING:
    from collections.abc import Mapping

    import numpy as np
    import onnxruntime as ort


logger = logging.getLogger(__name__)

_MB = 1024 * 1024

DevicePlacement = Literal["cpu", "gpu"]
"""Device on which an ONNX session is loaded.  Matches Essentia C++ values."""


class VramFitError(RuntimeError):
    """Raised by :meth:`BaseONNXModel.load` when the VRAM coordinator rejects
    the GPU placement request for this model.

    The caller (typically the :attr:`ONNXModelCache.warm` setter) should catch
    this and retry the same model with ``device="cpu"``.
    """


class BaseONNXModel(ABC):
    """Abstract base for ONNX model session lifecycle management.

    Owns ``_session`` and ``_device``. Subclasses derive metadata from the
    ``.onnx`` path in their ``__init__`` and implement :meth:`run`.

    Session transitions are synchronous and blocking:

    - ``model.device = "gpu"`` — unloads, then reloads on GPU.
    - ``model.device = "cpu"`` — unloads, then reloads on CPU.
    - Setting the same device is a no-op.
    - ``model.device`` returns ``None`` while unloaded.
    """

    # Extra CUDA provider options for this model's sessions (none by default).
    cuda_options: ClassVar[Mapping[str, object]] = {}

    #: Whether the model may run on the GPU only: it is never moved to the CPU when the GPU has no room.
    gpu_only: ClassVar[bool] = False

    def _session_options(self) -> dict[str, Any]:
        """Keyword arguments for ``create_session``: the model's CUDA options, when it has any."""
        return {"cuda_options": self.cuda_options} if self.cuda_options else {}

    def _start_limit_mb(self) -> int:
        """The GPU memory limit this model starts with."""
        return OTHER_MODEL_GPU_MB

    def _full_block(self) -> np.ndarray | None:
        """An input of the largest size the model is ever given (values do not matter); None to skip the first run."""
        return None

    @property
    def gpu_limit_bytes(self) -> int:
        """The GPU memory limit of this model's sessions."""
        return self._raised_limit or self._start_limit_mb() * _MB

    def __init__(self, path: str) -> None:
        """Store the model path; does not load a session.

        Args:
            path: Absolute path to the ``.onnx`` file.

        """
        self._path: str = path
        self._session: ort.InferenceSession | None = None
        self._device: DevicePlacement | None = None
        self._raised_limit = 0  # GPU limit in bytes, when this model turned out to need more than it starts with
        #: Whether the GPU had no room for this model the last time it was to load or run there.
        self.spilled = False

    # ------------------------------------------------------------------
    # Session lifecycle
    # ------------------------------------------------------------------

    def load(self, device: DevicePlacement) -> None:
        """Create and store an ONNX session for *device*.

        On the GPU, with a worker context registered:

        1. The model's limit is registered as a promise; the coordinator checks it against
           what the GPU has left.
        2. The session is created with that limit and runs one full-size block, twice (ONNX
           Runtime plans its memory in the first run and uses the plan from the second). So
           the largest need is met first, and smaller blocks fit into what it left.
        3. If that runs out of the limit, the model really needs more on this GPU: the limit is
           raised for as long as this process lives, and the load starts again.

        Without a worker context (tests), there is no limit, promise or first run.

        Args:
            device: Target execution device (``"cpu"`` or ``"gpu"``).

        Raises:
            VramFitError: If ``device == "gpu"`` and the model cannot run there:
                the GPU has no room (:attr:`spilled` is then set, and the model
                is worth another try later), or CUDA does not work.

        """
        ctx = _worker_ctx.get_worker_context() if device == "gpu" else None
        if ctx is None:
            self._session = backend_onnx.create_session(self._path, device, None, **self._session_options())
            self._device = device
            return
        db, worker_id = ctx
        self.spilled = False
        while True:
            limit = self.gpu_limit_bytes
            if not _coordinator.register_vram_promise(db, worker_id, os.getpid(), self._path, limit / _MB):
                self.spilled = True
                raise VramFitError(f"VRAM coordinator rejected GPU placement for {self._path}: no room on the GPU")
            try:
                self._session = backend_onnx.create_session(self._path, "gpu", limit, **self._session_options())
                self._device = "gpu"
                block = self._full_block()
                if block is not None:
                    self._run(block)
                    self._run(block)
                return
            except Exception as error:
                self._session = None
                self._device = None
                _coordinator.release_vram_promise(db, worker_id, self._path)
                requested = parse_oom_requested_bytes(error)
                if requested is not None:
                    self._raise_limit(requested, "to load")
                    continue
                if isinstance(error, backend_onnx.CudaUnavailableError):
                    raise VramFitError(f"{self._path} cannot run on the GPU: {error}") from error
                if is_gpu_resource_error(error):
                    self.spilled = True
                    raise VramFitError(f"GPU has no room for {self._path}: {error}") from error
                if backend_onnx.is_provider_failure(error):
                    raise VramFitError(f"{self._path} cannot run on the GPU: {error}") from error
                raise

    def _raise_limit(self, requested_bytes: int, why: str) -> None:
        """Raise this model's GPU limit after a new session ran out of it."""
        before = self.gpu_limit_bytes
        self._raised_limit = grown_limit(before, requested_bytes)
        logger.warning(
            "[gpu] %s needs more than %d MB %s (it asked for %.1f MB more): its limit is now %d MB",
            self._path,
            before // _MB,
            why,
            requested_bytes / _MB,
            self._raised_limit // _MB,
        )

    def unload(self) -> None:
        """Release the ONNX session and free associated memory.

        If the model was loaded on GPU and a worker context is registered,
        releases the VRAM promise from the coordinator so the headroom is
        returned to the fleet.
        """
        if self._device == "gpu":
            ctx = _worker_ctx.get_worker_context()
            if ctx is not None:
                db, worker_id = ctx
                _coordinator.release_vram_promise(db, worker_id, self._path)
        self._session = None
        self._device = None

    # ------------------------------------------------------------------
    # Device property (getter + setter)
    # ------------------------------------------------------------------

    @property
    def device(self) -> DevicePlacement | None:
        """Current device, or ``None`` if not loaded."""
        return self._device

    @device.setter
    def device(self, value: DevicePlacement) -> None:
        """Transition to *value*, unloading then reloading if needed.

        No-op if already loaded on the requested device.

        If *value* is ``"gpu"`` and the VRAM coordinator rejects the request,
        the model is loaded on CPU instead and :exc:`VramFitError` is re-raised
        so the caller knows the preferred device was not honoured. A
        :attr:`gpu_only` model stays unloaded.
        """
        if value == self._device:
            return
        self.unload()
        try:
            self.load(value)
        except VramFitError:
            if self.gpu_only:
                raise
            logger.warning(
                "[model] VRAM coordinator rejected GPU for %s — falling back to CPU",
                self._path,
            )
            self.load("cpu")
            raise

    # ------------------------------------------------------------------
    # Inference (subclass responsibility)
    # ------------------------------------------------------------------

    @abstractmethod
    def _run(self, inputs: np.ndarray) -> np.ndarray:
        """Execute one forward pass on *inputs*.

        Subclasses implement this.  External callers use :meth:`run`, which
        wraps this with BFC-arena OOM recovery.

        Raises:
            RuntimeError: If the model is not loaded.

        """

    def run(self, inputs: np.ndarray) -> np.ndarray:
        """Run inference; recover when the GPU limit or the GPU itself runs out.

        Blocks of many sizes leave unused pieces in a session's memory, so it can run out of a
        limit that is large enough. The model is then loaded again with the same limit, which
        starts from clean memory, and the block is tried again. Only if a new session runs out
        too does the block need more, and the limit is raised.

        When the GPU itself is full or fails, the model moves to the CPU. A :attr:`gpu_only` model is
        unloaded instead, and the error propagates. ONNX Runtime's own retry on the CPU is off, so
        the model never changes device unnoticed; only a full GPU sets :attr:`spilled`.

        Any other error propagates at once, and so does every error on the CPU or without a
        worker context (tests).

        Args:
            inputs: Input tensor for the model.

        Returns:
            Float32 output array from the model.

        Raises:
            RuntimeError: If the model is not loaded, or running it failed for
                another reason than memory.

        """
        new_session = False
        while True:
            try:
                return self._run(inputs)
            except Exception as error:
                if self._device != "gpu" or _worker_ctx.get_worker_context() is None:
                    raise
                requested = parse_oom_requested_bytes(error)
                if requested is None:
                    no_room = is_gpu_resource_error(error)
                    if not (no_room or backend_onnx.is_provider_failure(error)):
                        raise
                    if no_room:
                        self.spilled = True
                    if self.gpu_only:
                        self.unload()
                        raise
                    logger.warning("[gpu] %s failed on the GPU (%s): it moves to the CPU", self._path, error)
            # Outside the except block: until it ends, the error's traceback can keep the old session in memory.
            self.unload()
            if requested is None:
                self.load("cpu")
                continue
            block = f"for a block of shape {inputs.shape} of {_worker_ctx.get_current_song() or 'an unnamed song'}"
            if new_session:
                self._raise_limit(requested, block)
            else:
                logger.warning(
                    "[gpu] %s ran out of its %d MB %s (it asked for %.1f MB more): loading it again, same limit",
                    self._path,
                    self.gpu_limit_bytes // _MB,
                    block,
                    requested / _MB,
                )
            new_session = True
            try:
                self.load("gpu")
            except VramFitError:
                if self.gpu_only:
                    raise
                self.load("cpu")
