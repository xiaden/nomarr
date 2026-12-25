"""The process that makes the vibe vectors of songs that lack one (see ``TextSearchService`` for who starts it).

It runs in its own process so that it can hold GPU memory only while it works: the supervisor ends the
process when an analysis worker needs the GPU, and the memory is free when the process is gone. It tells
the supervisor what it does through one pipe: a ``SongDone`` for every song, and one ``Final`` at the end.
"""

from __future__ import annotations

import faulthandler
import logging
import multiprocessing
import os
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

import setproctitle

from nomarr.components.ml.onnx.ml_base import VramFitError
from nomarr.components.ml.resources.ml_vram_coordinator_comp import release_worker_promises
from nomarr.components.ml.resources.ml_worker_context_comp import register_worker_context
from nomarr.components.ml.text_search.ml_vibe_audio_comp import VibeAudioModel
from nomarr.components.ml.text_search.ml_vibe_text_comp import find_vibe_model
from nomarr.components.platform.resource_monitor_comp import check_nvidia_gpu_capability
from nomarr.helpers.constants.text_search import (
    VIBE_BACKFILL_DECODE_THREADS_CPU,
    VIBE_BACKFILL_DECODE_THREADS_GPU,
    VIBE_BACKFILL_GPU_RETRY_SECONDS,
    VIBE_BACKFILL_NICE,
    VIBE_BACKFILL_ONNX_THREADS,
    VIBE_BACKFILL_WORKER_ID,
)
from nomarr.helpers.constants.user_errors import VIBE_BACKFILL_FAILED
from nomarr.helpers.time_helper import internal_s
from nomarr.persistence.db import Database
from nomarr.services.workers.discovery_worker import configure_subprocess_logging
from nomarr.workflows.processing.backfill_vibe_vectors_wf import VibeOutcome, backfill_vibe_vectors_workflow

if TYPE_CHECKING:
    from collections.abc import Collection
    from multiprocessing.connection import Connection
    from multiprocessing.synchronize import Event as EventType

logger = logging.getLogger(__name__)


class FinalKind(Enum):
    """How the process ended its work (its last message)."""

    FINISHED = "finished"  # no song is left that it may try
    STOPPED = "stopped"  # the supervisor asked it to stop
    GPU_RETRY = "gpu_retry"  # it worked on the CPU for the retry time: start another to try the GPU again
    FAILED = "failed"  # see the message


@dataclass(frozen=True)
class SongDone:
    """One song was dealt with."""

    outcome: VibeOutcome
    path: str


@dataclass(frozen=True)
class Final:
    """The last message of the process."""

    kind: FinalKind
    message: str | None = None


class VibeBackfillWorker(multiprocessing.Process):
    """Decodes songs on a few threads and embeds them on the GPU, or on the CPU when there is no room."""

    def __init__(
        self,
        database_url: str,
        models_dir: str,
        skip: Collection[str],
        stop_event: EventType,
        conn: Connection,
    ) -> None:
        # A daemon, so it cannot outlive the application that started it.
        super().__init__(name="vibe-backfill", daemon=True)
        self._database_url = database_url
        self._models_dir = models_dir
        self._skip = list(skip)
        self._stop_event = stop_event
        self._conn = conn
        self._parent_gone = False

    def run(self) -> None:
        """Work, send the last message, and leave at once."""
        # Before anything starts a thread: threads inherit this, so decode and model work run at it too.
        try:
            os.nice(max(0, VIBE_BACKFILL_NICE - os.nice(0)))
        except OSError:
            logger.warning("[vibe-backfill] Could not lower its priority", exc_info=True)
        configure_subprocess_logging()
        faulthandler.enable()
        setproctitle.setproctitle("nomarr-vibe-backfill")
        code = self._work_and_report()
        # Leave without the normal exit: Python would first wait for decode threads that are still busy with a long
        # file. Every vector is committed on its own, and the last message is sent, so nothing is lost.
        logging.shutdown()
        os._exit(code)

    def _work_and_report(self) -> int:
        try:
            final = self._work()
        except Exception:
            logger.exception("[vibe-backfill] Failed")
            final = Final(FinalKind.FAILED, VIBE_BACKFILL_FAILED)
        self._send(final)
        return 1 if final.kind is FinalKind.FAILED else 0

    def _work(self) -> Final:
        db = Database(url=self._database_url)
        register_worker_context(db, VIBE_BACKFILL_WORKER_ID)
        try:
            release_worker_promises(db, VIBE_BACKFILL_WORKER_ID)
        except Exception:
            logger.warning("[vibe-backfill] Could not clear old GPU promises", exc_info=True)
        files = find_vibe_model(self._models_dir)
        if files is None:
            msg = "The vibe model is not installed."
            raise RuntimeError(msg)
        model = VibeAudioModel(str(files.audio), files.tag, VIBE_BACKFILL_ONNX_THREADS)
        has_gpu = check_nvidia_gpu_capability()
        if has_gpu:
            try:
                model.load("gpu")
            except VramFitError:
                logger.info("[vibe-backfill] No room on the GPU: working on the CPU for a while")
                model.load("cpu")
        else:
            model.load("cpu")
        # The model may also move itself to the CPU in the middle of a run (the GPU filled up).
        on_cpu_since: list[float] = []  # empty, or the time it was first seen on the CPU of a machine with a GPU

        def cpu_time_over() -> bool:
            if has_gpu and model.device == "cpu" and not on_cpu_since:
                on_cpu_since.append(internal_s().value)
            return bool(on_cpu_since) and internal_s().value - on_cpu_since[0] >= VIBE_BACKFILL_GPU_RETRY_SECONDS

        def should_stop() -> bool:
            return self._stop_event.is_set() or self._parent_gone or not self._parent_alive() or cpu_time_over()

        backfill_vibe_vectors_workflow(
            db,
            model,
            skip=self._skip,
            should_stop=should_stop,
            report=lambda outcome, path: self._send(SongDone(outcome, path)),
            decode_threads=VIBE_BACKFILL_DECODE_THREADS_GPU
            if model.device == "gpu"
            else VIBE_BACKFILL_DECODE_THREADS_CPU,
        )
        # The model is not unloaded and its promise not released here: the supervisor releases it once this process
        # is gone, so a released promise always means the GPU memory is really free.
        if self._stop_event.is_set() or self._parent_gone:
            return Final(FinalKind.STOPPED)
        return Final(FinalKind.GPU_RETRY if cpu_time_over() else FinalKind.FINISHED)

    def _parent_alive(self) -> bool:
        parent = multiprocessing.parent_process()
        return parent is None or parent.is_alive()

    def _send(self, message: SongDone | Final) -> None:
        """Tell the supervisor; a closed pipe means it is gone, and the work ends."""
        try:
            self._conn.send(message)
        except OSError, EOFError:
            self._parent_gone = True
