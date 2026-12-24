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
    is_gpu_resource_error,
    parse_oom_requested_bytes,
    starting_vram_limit,
    update_model_vram_from_oom,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    import numpy as np
    import onnxruntime as ort


logger = logging.getLogger(__name__)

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

    def __init__(self, path: str) -> None:
        """Store the model path; does not load a session.

        Args:
            path: Absolute path to the ``.onnx`` file.

        """
        self._path: str = path
        self._session: ort.InferenceSession | None = None
        self._device: DevicePlacement | None = None
        self._vram_limit = 0  # arena cap of the last GPU session, in bytes
        #: Whether the GPU had no room for this model the last time it was to load or run there.
        self.spilled = False

    # ------------------------------------------------------------------
    # Session lifecycle
    # ------------------------------------------------------------------

    def load(self, device: DevicePlacement) -> None:
        """Create and store an ONNX session for *device*.

        When *device* is ``"gpu"``, retrieves the worker context from
        the process-local registry and:

        1. Starts from the model's settled arena cap
           (``db.app.get_model_vram_limit``), or a small starting reservation
           when none has settled yet, so a session never runs uncapped.
        2. Registers that cap as a fleet promise; the coordinator checks it
           against actual GPU usage and committed promises.  Raises
           :exc:`VramFitError` when there is no room.
        3. Creates the session with that cap.  An arena OOM during creation
           grows and stores the cap and retries; any other CUDA resource
           failure raises :exc:`VramFitError` so the caller uses CPU.

        If no worker context is registered (tests), both the DB read and the
        coordinator check are skipped.

        Args:
            device: Target execution device (``"cpu"`` or ``"gpu"``).

        Raises:
            VramFitError: If ``device == "gpu"`` and the model cannot run there:
                the GPU has no room (:attr:`spilled` is then set, and the model
                is worth another try later), or CUDA does not work.

        """
        ctx = _worker_ctx.get_worker_context() if device == "gpu" else None
        if ctx is None:
            # CPU, or a GPU load outside a worker (tests): no cap, no promise.
            self._session = backend_onnx.create_session(self._path, device, None, **self._session_options())
            self._device = device
            return
        db, worker_id = ctx
        self.spilled = False
        limit = starting_vram_limit(db.app.get_model_vram_limit(self._path))
        while True:
            logger.debug("[model] load(%s) gpu: arena cap %d bytes", self._path, limit)
            if not _coordinator.register_vram_promise(db, worker_id, os.getpid(), self._path, limit / (1024 * 1024)):
                self.spilled = True
                raise VramFitError(f"VRAM coordinator rejected GPU placement for {self._path}: no room on the GPU")
            try:
                self._session = backend_onnx.create_session(self._path, "gpu", limit, **self._session_options())
            except backend_onnx.CudaUnavailableError as error:
                _coordinator.release_vram_promise(db, worker_id, self._path)
                raise VramFitError(f"{self._path} cannot run on the GPU: {error}") from error
            except Exception as error:
                _coordinator.release_vram_promise(db, worker_id, self._path)
                requested = parse_oom_requested_bytes(error)
                if requested is not None:
                    # The cap was too small to even initialise: grow it and retry.
                    limit = update_model_vram_from_oom(db, self._path, limit, requested)
                    continue
                if is_gpu_resource_error(error):
                    self.spilled = True
                    raise VramFitError(f"GPU has no room for {self._path}: {error}") from error
                raise
            self._device = "gpu"
            self._vram_limit = limit
            return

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

        No-op if already loaded on the requested device.  VRAM limit is
        re-fetched from the DB on reload so OOM-updated values are respected.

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
        """Run inference, self-healing and falls back to CPU when needed.

        The loop repeats until either:
        - inference succeeds, or
        - the model is running on CPU (no further VRAM adjustments possible),
          in which case the error propagates.

        A :attr:`gpu_only` model never moves to the CPU: when the GPU has no room
        it is unloaded and the error propagates.

        Non-BFC errors (wrong shapes, missing session, etc.) are re-raised
        immediately on the first occurrence.

        Args:
            inputs: Input tensor for the model.

        Returns:
            Float32 output array from the model.

        Raises:
            RuntimeError: If the model is not loaded, inputs are invalid, or
                the error is not a recoverable BFC arena OOM.

        """
        while True:
            try:
                return self._run(inputs)
            except Exception as e:
                if self._device != "gpu":
                    raise  # already on CPU — nothing to heal
                requested = parse_oom_requested_bytes(e)
                ctx = _worker_ctx.get_worker_context()
                if requested is None and ctx is not None and is_gpu_resource_error(e):
                    self.spilled = True
                    if self.gpu_only:
                        self.unload()
                        raise
                    # The device itself is full (not this session's cap): this
                    # model runs on CPU from here on.
                    logger.warning("[model] GPU has no room for %s (%s) — moving it to CPU", self._path, e)
                    self.unload()
                    self.load("cpu")
                    continue
                if requested is None:
                    raise  # not a BFC arena OOM — propagate unchanged
                if ctx is None:
                    raise  # test context — no DB, cannot self-heal
                db, _ = ctx
                new_limit = update_model_vram_from_oom(db, self._path, self._vram_limit, requested)
                logger.warning(
                    "[model] BFC OOM on %s (requested=%d bytes) — "
                    "updated DB limit to %d bytes; reloading (will fall to CPU if still too large)",
                    self._path,
                    requested,
                    new_limit,
                )
                # Force a reload to pick up the updated VRAM limit from DB.
                # Cannot use self.device = "gpu" here — the setter is a no-op
                # when _device is already "gpu" (session failed at inference
                # time, not at load time).
                self.unload()
                try:
                    self.load("gpu")
                except VramFitError:
                    if self.gpu_only:
                        raise
                    # Coordinator rejected the larger limit — not enough free
                    # VRAM in the fleet.  Model is already on CPU after the
                    # VramFitError path in load().  Loop will see
                    # self._device == "cpu" and raise on next iteration.
                    self.load("cpu")
