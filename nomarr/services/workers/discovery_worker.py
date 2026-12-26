"""Discovery worker subprocess for ML-based file tagging."""

from __future__ import annotations

import contextlib
import json
import logging
import multiprocessing
import multiprocessing.connection
import os
import threading
import time
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import wait as futures_wait
from multiprocessing import Event
from typing import TYPE_CHECKING, Any, NamedTuple

from nomarr.components.library.library_song_mutation_comp import update_last_tagged_at
from nomarr.helpers.constants.file_states import (
    STATE_CALIBRATED,
    STATE_ERRORED,
    STATE_NOT_CALIBRATED,
    STATE_NOT_ERRORED,
    STATE_NOT_PROCESSED,
    STATE_NOT_VECTORS_EXTRACTED,
    STATE_PROCESSED,
    STATE_VECTORS_EXTRACTED,
)
from nomarr.helpers.constants.resource_limits import MIN_RAM_TO_LOAD_MODELS_MB
from nomarr.helpers.constants.text_search import (
    VIBE_BACKFILL_WORKER_ID,
    VIBE_BACKFILL_YIELD_WAIT_SECONDS,
    VIBE_SAMPLE_RATE,
)
from nomarr.helpers.constants.worker_limits import (
    CACHE_IDLE_TIMEOUT_S,
    CLAIM_RELEASE_ATTEMPTS,
    CLAIM_RELEASE_RETRY_S,
    DISCOVERY_WORKER_ID_PREFIX,
    GPU_RETURN_CHECK_S,
    MAX_CONSECUTIVE_ERRORS,
    RESOURCE_EXHAUSTED_BACKOFF_S,
    WORKER_PENDING_WRITE_TIMEOUT_S,
)
from nomarr.helpers.dataclasses.song_tag_dataclass import SongMoods
from nomarr.helpers.thread_name_helper import thread_initializer
from nomarr.helpers.time_helper import internal_ms, internal_s, now_ms

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping
    from multiprocessing.synchronize import Event as EventType

    from nomarr.components.ml.onnx.ml_base import DevicePlacement as _DevicePlacement
    from nomarr.components.ml.onnx.ml_cache import ONNXModelCache
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.helpers.dataclasses.tier_cutoffs_dataclass import TierCutoffs
    from nomarr.helpers.dto.ml_dto import LoadAudioMonoResult
    from nomarr.helpers.dto.processing_dto import DeferredFileWrites, ProcessorConfig
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)
HEALTH_FRAME_INTERVAL_S = 3.0  # Send health frame every 3 seconds (faster than 5s staleness check)
IDLE_SLEEP_S = 1.0  # Sleep when no work available
BACKFILL_YIELD_POLL_S = 0.25  # How often a GPU worker looks whether the vibe backfill has left the GPU
# Minimum gap between idle pipeline-completion DB checks per worker. The first idle poll
# after work (or after start) always checks, so completion is detected promptly.
IDLE_PIPELINE_CHECK_INTERVAL_S = 30.0
HEALTH_FRAME_PREFIX = "HEALTH|"
IDLE_FRAME_PREFIX = "IDLE|"  # Frame prefix for idle/active state signals
PREFETCH_SHUTDOWN_WAIT_S = 120.0  # A started decode cannot be interrupted; wait for it on stop
# Songs are claimed and decoded ahead of the one being processed. Decoding (~230 ms
# mean, long tail on long tracks and NFS stalls) took longer than the rest of a song
# (~170 ms), so two decode slots, each up to four songs ahead (8 claims), keep the
# queue full and the bottleneck moves to compute. Worst case holds 8 decoded songs.
PREFETCH_DECODE_SLOTS = 2
PREFETCH_DEPTH = PREFETCH_DECODE_SLOTS * 4
# numpy's OpenBLAS starts one thread per core at import, and they spin in the
# kernel after every call. A worker's BLAS work (the mel filterbank, ~100 MFLOP
# per block) is far too small to share, and the spinning starved the worker's own
# decode and inference threads, so worker processes get one BLAS thread.
# CUDA numbers GPUs by speed unless told otherwise; the GPU memory readings are of the first GPU
# nvidia-smi lists, so workers use the same numbering.
WORKER_THREAD_ENV = {"OPENBLAS_NUM_THREADS": "1", "CUDA_DEVICE_ORDER": "PCI_BUS_ID"}


@contextlib.contextmanager
def worker_thread_env() -> Iterator[None]:
    """Set WORKER_THREAD_ENV while a worker process is spawned, then restore.

    Spawned children copy the parent's environment when they start, so this
    reaches only the worker. A value the operator already set is kept.
    """
    added = [name for name in WORKER_THREAD_ENV if name not in os.environ]
    for name in added:
        os.environ[name] = WORKER_THREAD_ENV[name]
    try:
        yield
    finally:
        for name in added:
            os.environ.pop(name, None)


def configure_subprocess_logging() -> None:
    """Log to logs/nomarr.log and stdout at INFO, as every worker process does."""
    import logging.handlers
    import sys
    from pathlib import Path

    from nomarr.helpers.logging_helper import NomarrLogFilter

    log_format = "%(asctime)s %(levelname)s %(nomarr_identity_tag)s %(nomarr_role_tag)s%(context_str)s%(message)s"
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)
    file_handler = logging.handlers.RotatingFileHandler(
        log_dir / "nomarr.log", maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(logging.Formatter(log_format))
    file_handler.addFilter(NomarrLogFilter())
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(logging.Formatter(log_format))
    console_handler.addFilter(NomarrLogFilter())
    logging.basicConfig(level=logging.INFO, handlers=[file_handler, console_handler], force=True)


class _LibraryUnavailableError(Exception):
    """The library folder of a claimed song cannot be read; the song itself is not at fault."""


class _NextSong(NamedTuple):
    """The song claimed ahead of time, with its decode (waveform by sample rate) already running."""

    song: SongIdentity
    audio: Future[dict[int, LoadAudioMonoResult]]


def _validate_database_url(database_url: str) -> None:
    """Reject unusable worker database configuration before engine creation."""
    from sqlalchemy.engine import make_url

    if not isinstance(database_url, str):
        msg = f"database URL must be a string, got {type(database_url).__name__}"
        raise ValueError(msg)
    if not database_url:
        raise ValueError("database URL is empty")
    parsed_url = make_url(database_url)
    if not parsed_url.drivername.startswith("postgresql") or not parsed_url.database:
        raise ValueError("database URL must be a PostgreSQL URL with a database name")


class _IdleCheckLimiter:
    """Rate-limits the idle pipeline-completion check with a monotonic clock."""

    def __init__(self, interval_s: float = IDLE_PIPELINE_CHECK_INTERVAL_S) -> None:
        self._interval_s = interval_s
        self._next_due: float | None = None  # None: check on the next idle poll

    def due(self, now: float) -> bool:
        """Return True (and arm the next deadline) when a check should run now."""
        if self._next_due is not None and now < self._next_due:
            return False
        self._next_due = now + self._interval_s
        return True

    def reset(self) -> None:
        """Work was done: the next idle poll checks immediately."""
        self._next_due = None


def _check_idle_pipeline_completion(db: Database, health_pipe: multiprocessing.connection.Connection | None) -> int:
    """Mark libraries whose songs are all analysed, and tell the main process so the pipeline moves on."""
    from nomarr.components.library.library_records_comp import find_ml_complete_libraries
    from nomarr.components.library.library_scan_state_comp import transition_pipeline_axis
    from nomarr.helpers.constants.pipeline_states import ML_COMPLETE, ML_STATE_FIELD
    from nomarr.helpers.dto.health_dto import PIPELINE_FRAME_PREFIX

    transitions_fired = 0
    for library in find_ml_complete_libraries(db):
        try:
            transition_pipeline_axis(db, library, ML_STATE_FIELD, ML_COMPLETE)
        except (LookupError, ValueError) as exc:
            logger.warning(
                "Could not complete idle pipeline for library %s (%s): %s",
                library.name,
                library.root_path,
                exc,
                exc_info=True,
            )
            continue
        transitions_fired += 1
    if transitions_fired > 0 and health_pipe is not None:
        try:
            health_pipe.send(PIPELINE_FRAME_PREFIX + "analysis_complete")
        except (OSError, BrokenPipeError) as exc:
            logger.debug("Idle pipeline trigger send failed: %s", exc)
    return transitions_fired


def _malloc_trim() -> None:
    """Release freed heap memory back to the OS on Linux."""
    import ctypes
    import sys

    if sys.platform != "linux":
        return
    with contextlib.suppress(OSError):
        ctypes.CDLL("libc.so.6").malloc_trim(0)


def _publish_moods(
    db: Database, song: SongIdentity, moods: SongMoods, cutoffs: Mapping[tuple[str, int], TierCutoffs] | None
) -> None:
    """Store a song's moods. Whatever goes wrong, the song waits for them and its analysis still counts.

    ``cutoffs`` are the ones the moods were decided with; None when no cut-off was involved.
    """
    from nomarr.components.library.library_song_state_comp import transition_song_state
    from nomarr.components.ml.calibration.ml_calibration_state_comp import load_cutoffs
    from nomarr.components.tagging.mood_publication_comp import publish_song_moods
    from nomarr.helpers.dataclasses.song_tag_dataclass import MoodReplacementCommand

    try:
        version = db.app.get_calibration_version()
        if version is None:
            raise RuntimeError("no calibration version is stored")
        publish_song_moods(db, [MoodReplacementCommand(song, moods.assignments, version, moods.head_scores)])
        # A change of the cut-offs sends every calibrated song back, but this one was not calibrated yet
        # when that happened between reading them and here.
        if cutoffs is not None and load_cutoffs(db) != cutoffs:
            transition_song_state(db, [song], STATE_CALIBRATED, STATE_NOT_CALIBRATED)
    except Exception:
        logger.exception("The moods of %s were not stored; it waits for them", song.normalized_path)


def _execute_deferred_writes(
    db: Database,
    writes: DeferredFileWrites,
    worker_id: str,
    record: Callable[[str, float], None] | None = None,
) -> None:
    """Persist deferred file writes and release the worker claim.

    ``record`` receives how long the whole write took (stage ``"write"``, ms).
    """
    started = internal_ms().value
    from nomarr.components.conversion.conversion_record_comp import record_first_assessment
    from nomarr.components.library.library_song_mutation_comp import set_chromaprint
    from nomarr.components.library.library_song_state_comp import transition_song_state
    from nomarr.components.workers.worker_discovery_comp import release_claim
    from nomarr.helpers.dataclasses.ml_output_stream_dataclass import OutputStreamWrite
    from nomarr.helpers.dataclasses.vector_dataclass import BackboneInferenceWrite

    # One song, about nine facade steps (claim release included): resolve it once for all of them.
    with db.pinned_song_ids():
        try:
            if writes.chromaprint:
                set_chromaprint(db, writes.song, writes.chromaprint)
            if writes.conversion_source is not None:
                try:
                    record_first_assessment(db, writes.song, source=writes.conversion_source)
                except Exception:  # advisory: the song's analysis counts without it, and the next one measures again
                    logger.warning("The source record of %s was not stored", writes.path, exc_info=True)
            if writes.raw_output_streams or writes.backbone_vectors:
                # Streams once, every backbone's vectors and embedding stream, one transaction.
                db.ml.replace_song_analysis_results(
                    writes.song,
                    output_streams=[
                        OutputStreamWrite(
                            output_id=stream.output_id,
                            values=stream.values,
                            output_index=stream.output_index,
                        )
                        for stream in writes.raw_output_streams
                    ],
                    backbones=[
                        BackboneInferenceWrite(
                            backbone=part.backbone,
                            vectors=tuple(part.vectors),
                            embedding_stream=part.embedding_stream,
                        )
                        for part in writes.backbone_vectors
                    ],
                )
                # Its old moods came from the scores just replaced: until the new ones are stored it has none.
                transition_song_state(db, [writes.song], STATE_CALIBRATED, STATE_NOT_CALIBRATED)
            if writes.moods is not None:
                _publish_moods(db, writes.song, writes.moods, writes.cutoffs)
            transition_song_state(db, [writes.song], STATE_NOT_PROCESSED, STATE_PROCESSED)
            update_last_tagged_at(db, writes.song)
            transition_song_state(db, [writes.song], STATE_NOT_VECTORS_EXTRACTED, STATE_VECTORS_EXTRACTED)
            if writes.failed_backbones or writes.failed_heads:
                transition_song_state(db, [writes.song], STATE_NOT_ERRORED, STATE_ERRORED)
                logger.error(
                    "[%s] %s marked errored; stored without the failed backbones %s and heads %s",
                    worker_id,
                    writes.path,
                    writes.failed_backbones,
                    writes.failed_heads,
                )
            logger.debug("[%s] Async writes done for %s", worker_id, writes.path)
        except Exception:
            outcome = "marked errored until its file changes or errored songs are retried"
            try:
                transition_song_state(db, [writes.song], STATE_NOT_ERRORED, STATE_ERRORED)
            except Exception:
                outcome = "not marked errored (that failed too), so it is analysed again"
                logger.warning("[%s] Failed to set errored state for %s", worker_id, writes.path, exc_info=True)
            logger.exception("[%s] Async write failed for %s: %s", worker_id, writes.path, outcome)
        finally:
            # Raising here would fail the write's Future and with it every later song's wait on it.
            for attempt in range(1, CLAIM_RELEASE_ATTEMPTS + 1):
                try:
                    release_claim(db, writes.song, worker_id)
                    break
                except Exception:
                    if attempt == CLAIM_RELEASE_ATTEMPTS:
                        logger.warning(
                            "[%s] Could not release the claim of %s in %d tries; it stays until this worker restarts",
                            worker_id,
                            writes.path,
                            attempt,
                            exc_info=True,
                        )
                    else:
                        time.sleep(CLAIM_RELEASE_RETRY_S)
            if record is not None:
                record("write", internal_ms().value - started)


# OS names of the decode and write threads.
DECODE_THREAD_OS_NAME = "nomarr-decode"
WRITE_THREAD_OS_NAME = "nomarr-write"


def io_thread_nice() -> int | None:
    """Nice value for the decode and write threads (NOMARR_IO_THREAD_NICE), or None to inherit."""
    raw = os.environ.get("NOMARR_IO_THREAD_NICE", "").strip()
    if not raw:
        return None
    try:
        return max(-20, min(19, int(raw)))
    except ValueError:
        logger.warning("Ignoring NOMARR_IO_THREAD_NICE=%r (not an integer)", raw)
        return None


PROGRESS_LOG_INTERVAL_S = 60.0
# Per-song stages reported in the progress line, in pipeline order.
_PROGRESS_STAGES = (
    ("claim_ahead", "claiming ahead"),
    ("decode_wait", "waiting for decode"),
    ("workflow", "analysis"),
    ("trim", "heap trim"),
    ("write_wait", "waiting for the previous write"),
    ("loop", "whole loop"),
    ("write", "write (own thread)"),
    ("decode", "decode (own slot)"),
)


class _ProgressLog:
    """One INFO line per minute while a worker is busy: songs done, rate, failures.

    Per-song lines stay at DEBUG; without this a working worker is silent at INFO.
    """

    def __init__(self, worker_id: str) -> None:
        self.worker_id = worker_id
        self.window_start = internal_s().value
        self.done = 0
        self.failed = 0
        self._lock = threading.Lock()  # the write thread records too
        self._stage_ms: dict[str, float] = {}
        self._stage_n: dict[str, int] = {}

    def add_time(self, stage: str, ms: float) -> None:
        """Record one song's time in a pipeline stage (any thread)."""
        with self._lock:
            self._stage_ms[stage] = self._stage_ms.get(stage, 0.0) + ms
            self._stage_n[stage] = self._stage_n.get(stage, 0) + 1

    def _stage_summary(self) -> str:
        with self._lock:
            parts = [
                f"{label} {self._stage_ms[stage] / self._stage_n[stage]:.0f} ms"
                for stage, label in _PROGRESS_STAGES
                if self._stage_n.get(stage)
            ]
            self._stage_ms.clear()
            self._stage_n.clear()
        return f"; per song: {', '.join(parts)}" if parts else ""

    def song_done(self, total: int) -> None:
        self.done += 1
        self._maybe_log(total)

    def song_failed(self) -> None:
        self.failed += 1

    def _maybe_log(self, total: int) -> None:
        elapsed = internal_s().value - self.window_start
        if elapsed < PROGRESS_LOG_INTERVAL_S:
            return
        logger.info(
            "[%s] %d songs in the last %.0fs (%.2f/s, %.2fs each)%s; %d since start%s",
            self.worker_id,
            self.done,
            elapsed,
            self.done / elapsed,
            elapsed / max(self.done, 1),
            f", {self.failed} failed" if self.failed else "",
            total,
            self._stage_summary(),
        )
        self.window_start = internal_s().value
        self.done = 0
        self.failed = 0


class DiscoveryWorker(multiprocessing.Process):
    """Multiprocessing worker that claims and processes audio files through the ML pipeline."""

    def __init__(
        self,
        worker_id: str,
        db_hosts: str,
        db_password: str,
        processor_config_dict: dict[str, Any],
        stop_event: EventType | None = None,
        health_pipe: multiprocessing.connection.Connection | None = None,
        prefer_gpu: bool = True,
    ) -> None:
        """Initialize the discovery worker process."""
        super().__init__()
        self.worker_id = worker_id
        self.db_hosts = db_hosts
        self.db_password = db_password
        self.processor_config_dict = processor_config_dict
        self._stop_event = stop_event or Event()
        self._health_pipe = health_pipe
        self._current_status: str = "pending"
        self.prefer_gpu = prefer_gpu

    def start(self) -> None:
        """Spawn the worker process with single-threaded BLAS (see WORKER_THREAD_ENV)."""
        with worker_thread_env():
            super().start()

    def _send_health_frame(self, status: str) -> None:
        if self._health_pipe is None:
            return
        frame = HEALTH_FRAME_PREFIX + json.dumps({"component_id": self.worker_id, "status": status})
        try:
            self._health_pipe.send(frame)
        except (OSError, BrokenPipeError) as exc:
            logger.debug("[%s] Failed to send health frame: %s", self.worker_id, exc)

    def _health_writer_loop(self) -> None:
        while not self._stop_event.is_set():
            self._send_health_frame(self._current_status)
            for _ in range(int(HEALTH_FRAME_INTERVAL_S * 10)):
                if self._stop_event.is_set():
                    break
                time.sleep(0.1)

    def _preflight_and_connect(self) -> tuple[Database, ProcessorConfig] | None:
        """Run worker startup, connect to the database, and return initialized runtime state."""
        import faulthandler

        import setproctitle

        from nomarr.components.ml.audio.ml_audio_comp import set_stop_event
        from nomarr.components.ml.onnx.ml_session_comp import is_available as ml_is_available
        from nomarr.components.ml.resources.ml_vram_coordinator_comp import release_worker_promises
        from nomarr.components.ml.resources.ml_worker_context_comp import register_worker_context
        from nomarr.helpers.dto.processing_dto import ProcessorConfig
        from nomarr.persistence.db import Database

        configure_subprocess_logging()
        faulthandler.enable()
        setproctitle.setproctitle(f"nomarr-{self.worker_id}")
        set_stop_event(self._stop_event)
        if self._health_pipe is not None:
            threading.Thread(
                target=self._health_writer_loop, daemon=True, name=f"HealthWriter-{self.worker_id}"
            ).start()
        if not ml_is_available():
            logger.error("[%s] ML backend (ONNX) not available - marking unhealthy", self.worker_id)
            self._current_status = "unhealthy"
            time.sleep(10)
            return None
        try:
            # Engine creation parses the URL eagerly.  Keep malformed inherited
            # configuration from escaping the subprocess before health telemetry
            # and restart handling can observe the failure.
            _validate_database_url(self.db_hosts)
            db = Database(url=self.db_hosts)
        except Exception as exc:
            logger.exception("[%s] Invalid database URL during worker startup: %s", self.worker_id, exc)
            self._current_status = "unhealthy"
            self._send_health_frame("unhealthy")
            return None
        register_worker_context(db, self.worker_id)
        try:
            release_worker_promises(db, self.worker_id)
        except Exception:
            logger.warning("[%s] Failed to clear stale VRAM promises at startup", self.worker_id, exc_info=True)
        config = ProcessorConfig(**self.processor_config_dict)
        self._current_status = "healthy"
        db.app.update_health(self.worker_id, status="starting", last_seen=now_ms().value)
        db.app.update_health(self.worker_id, status="healthy", last_seen=now_ms().value)
        logger.info(
            "[%s] Discovery worker started (pid=%s, prefer_gpu=%s)",
            self.worker_id,
            os.getpid(),
            self.prefer_gpu,
        )
        return db, config

    def _evict_idle_cache(
        self, onnx_cache: ONNXModelCache | None, last_work_time: float | None, cache_warmed: bool
    ) -> tuple[ONNXModelCache | None, bool]:
        if onnx_cache is None or last_work_time is None or internal_s().value - last_work_time <= CACHE_IDLE_TIMEOUT_S:
            return onnx_cache, cache_warmed
        onnx_cache.warm = False
        logger.info("[%s] ONNX cache evicted due to idle timeout", self.worker_id)
        _malloc_trim()
        return None, False

    def _send_idle_frame(self, idle: bool) -> None:
        """Signal idle/active state to the main process."""
        if self._health_pipe is None:
            return
        frame = IDLE_FRAME_PREFIX + json.dumps({"idle": idle, "worker_id": self.worker_id})
        try:
            self._health_pipe.send(frame)
        except (OSError, BrokenPipeError) as exc:
            logger.debug("[%s] Failed to send idle frame: %s", self.worker_id, exc)

    def _wait_for_backfill_to_leave_gpu(self, db: Database) -> None:
        """Wait until the vibe backfill process holds no GPU memory, so the models load into free memory.

        The not-idle frame has gone out before this runs (see ``run``), which is what makes the backfill
        leave. Gives up after VIBE_BACKFILL_YIELD_WAIT_SECONDS or on a stop request, and goes on.
        """
        deadline = internal_s().value + VIBE_BACKFILL_YIELD_WAIT_SECONDS
        while any(p.worker_id == VIBE_BACKFILL_WORKER_ID for p in db.app.list_vram_promises()):
            if self._stop_event.is_set():
                return
            if internal_s().value >= deadline:
                logger.warning(
                    "[%s] The vibe backfill still holds GPU memory after %.0f s; loading the models anyway",
                    self.worker_id,
                    VIBE_BACKFILL_YIELD_WAIT_SECONDS,
                )
                return
            time.sleep(BACKFILL_YIELD_POLL_S)

    def _warm_onnx_cache(self, db: Database, config: ProcessorConfig) -> ONNXModelCache | None:
        """Load the models, on the GPU as far as it has room for them."""
        from nomarr.components.ml.onnx.ml_cache import ONNXModelCache as _ONNXModelCache

        try:
            if self.prefer_gpu:
                self._wait_for_backfill_to_leave_gpu(db)
            cache_device: _DevicePlacement = "gpu" if self.prefer_gpu else "cpu"
            onnx_cache = _ONNXModelCache.create(config.models_dir, cache_device, db=db)
            from nomarr.components.ml.resources import ml_vram_coordinator_comp as _coordinator

            onnx_cache.warm = True
            fleet = _coordinator.get_fleet_vram_state(db)
            vram = fleet["vram"]
            promises = fleet["promises"]
            device_lookup = {m._path: (m._device or "cpu").upper() for m in onnx_cache._all_models()}
            promise_rows = [
                f"  {p.worker_id:<20}  {os.path.basename(p.model_path):<40}  "
                f"{p.promised_mb:.0f} MB  [{device_lookup.get(p.model_path, 'UNKNOWN')}]"
                for p in promises
            ]
            logger.info(
                "[%s] ONNX cache ready (%d models). Fleet promises: %d  |  GPU %d/%d MB\n%s",
                self.worker_id,
                onnx_cache.model_count,
                len(promises),
                vram.get("used_mb", 0),
                vram.get("total_mb", 0),
                "\n".join(promise_rows) if promise_rows else "  (none)",
            )
            return onnx_cache
        except Exception as exc:
            logger.exception("[%s] Failed to warm ONNX model cache: %s", self.worker_id, exc)
            return None

    def _too_little_ram_to_load_models(self) -> bool:
        """Whether loading the models now could get the container killed. An unreadable value is not a reason to stop."""
        from nomarr.components.platform.resource_monitor_comp import get_available_ram_mb

        available_mb = get_available_ram_mb()
        if available_mb is None or available_mb >= MIN_RAM_TO_LOAD_MODELS_MB:
            return False
        logger.warning("[%s] Only %d MB of RAM is free; the models are not loaded yet", self.worker_id, available_mb)
        return True

    def _can_return_to_gpu(self, db: Database, onnx_cache: ONNXModelCache) -> bool:
        """Whether models that had to go to the CPU for lack of GPU memory would fit on the GPU now."""
        from nomarr.components.ml.resources.ml_vram_coordinator_comp import gpu_has_room

        try:
            needed_mb = onnx_cache.gpu_return_need_mb()
            return needed_mb is not None and gpu_has_room(db, needed_mb)
        except Exception:
            logger.warning("[%s] Could not check for room on the GPU", self.worker_id, exc_info=True)
            return False

    def _process_claimed_file(
        self,
        db: Database,
        song: SongIdentity,
        config: ProcessorConfig,
        onnx_cache: ONNXModelCache | None,
        pending_write: Future[None] | None,
        write_executor: ThreadPoolExecutor,
        audio: Future[dict[int, LoadAudioMonoResult]] | None = None,
    ) -> tuple[Future[None] | None, bool]:
        """Process a claimed file and schedule any deferred database writes."""
        import sys

        from nomarr.components.library.library_song_state_comp import transition_song_state
        from nomarr.components.ml.resources.ml_worker_context_comp import set_current_song
        from nomarr.components.workers.worker_discovery_comp import release_claim
        from nomarr.workflows.processing.process_file_wf import process_file_workflow

        logger.debug("[%s] Fetching file for %s", self.worker_id, song.normalized_path)
        song_value = db.library.get_song(song)
        if song_value is None:
            logger.warning("[%s] Claimed song %s not found in database", self.worker_id, song.normalized_path)
            release_claim(db, song, self.worker_id)
            return pending_write, False
        file_path = song_value.path
        try:
            file_size = os.path.getsize(file_path)
        except OSError:
            file_size = -1
        logger.debug("[%s] Processing %s (size=%d bytes)", self.worker_id, file_path, file_size)
        sys.stdout.flush()
        sys.stderr.flush()
        assert onnx_cache is not None, "onnx_cache must be warmed before processing"
        if audio is not None:
            started = internal_ms().value
            futures_wait([audio])  # never raises; the workflow handles a failed decode
            self._record_time("decode_wait", internal_ms().value - started)
        started = internal_ms().value
        set_current_song(file_path)
        result = process_file_workflow(path=file_path, config=config, db=db, song=song, cache=onnx_cache, audio=audio)
        self._record_time("workflow", internal_ms().value - started)
        logger.debug("[%s] Workflow returned for %s", self.worker_id, file_path)
        started = internal_ms().value
        _malloc_trim()
        self._record_time("trim", internal_ms().value - started)
        if pending_write is not None:
            started = internal_ms().value
            try:
                pending_write.result()
            except Exception:
                # The earlier song's write failed and has been dealt with there; it is not this song's failure.
                logger.exception("[%s] The previous song's write failed", self.worker_id)
            self._record_time("write_wait", internal_ms().value - started)
            pending_write = None
        if result.head_results.get("_crash", {}).get("status") == "crash":
            from nomarr.components.infrastructure.path_comp import any_library_folder_unavailable

            if any_library_folder_unavailable([file_path], db):
                # An unmounted or stalled library fails every read: the songs are fine, so none is marked errored.
                release_claim(db, song, self.worker_id)
                raise _LibraryUnavailableError(file_path)
            # Errored keeps the song and its data but takes it out of the queue until the
            # file changes on disk or errored songs are retried; releasing it alone would
            # re-claim the same undecodable file at once, hundreds of times a minute.
            logger.warning("[%s] Decoder crash while processing %s; marked errored", self.worker_id, file_path)
            transition_song_state(db, [song], STATE_NOT_ERRORED, STATE_ERRORED)
            release_claim(db, song, self.worker_id)
            return None, False
        if result.heads_processed == 0 and result.tags_written == 0:
            logger.info("[%s] Skipped %s (all heads skipped - likely too short)", self.worker_id, file_path)
            _publish_moods(db, song, SongMoods(None), None)
            transition_song_state(db, [song], STATE_NOT_PROCESSED, STATE_PROCESSED)
            update_last_tagged_at(db, song)
            release_claim(db, song, self.worker_id)
            return None, True
        if result.deferred_writes is not None:
            pending_write = write_executor.submit(
                _execute_deferred_writes, db, result.deferred_writes, self.worker_id, self._record_time
            )
            timing = f" | {result.timing_summary}" if result.timing_summary else ""
            logger.debug(
                "[%s] Completed %s in %.2fs (%d heads, %d tags)%s",
                self.worker_id,
                result.file_path,
                result.elapsed,
                result.heads_processed,
                result.tags_written,
                timing,
            )
            return pending_write, True
        release_claim(db, song, self.worker_id)
        return pending_write, True

    def _handle_process_error(self, db: Database, song: SongIdentity, error: Exception, consecutive_errors: int) -> int:
        from nomarr.components.library.library_song_state_comp import transition_song_state
        from nomarr.components.workers.worker_discovery_comp import release_claim

        next_errors = consecutive_errors + 1
        logger.error("[%s] Error processing %s: %s", self.worker_id, song.normalized_path, error)
        try:
            transition_song_state(db, [song], STATE_NOT_ERRORED, STATE_ERRORED)
        except Exception:
            logger.warning(
                "[%s] Failed to set errored state for %s", self.worker_id, song.normalized_path, exc_info=True
            )
        release_claim(db, song, self.worker_id)
        if next_errors >= MAX_CONSECUTIVE_ERRORS:
            logger.error("[%s] Too many consecutive errors (%d), shutting down", self.worker_id, next_errors)
        return next_errors

    def _claim_and_prefetch(
        self, db: Database, executor: ThreadPoolExecutor, onnx_cache: ONNXModelCache | None
    ) -> _NextSong | None:
        """Claim the next song and start decoding it while the current one runs.

        Decoding releases the GIL, so the next song's decode overlaps the current
        song's mel, inference and writes instead of following them.
        """
        from nomarr.components.library.library_song_query_comp import stored_chromaprint
        from nomarr.components.ml.audio.ml_audio_comp import load_audio_mono_rates
        from nomarr.components.workers.worker_discovery_comp import discover_and_claim_file, release_claim
        from nomarr.workflows.processing.process_file_wf import song_needs_source_record, song_needs_vibe_vector

        if onnx_cache is None or self._stop_event.is_set():
            return None
        song = discover_and_claim_file(db, self.worker_id)
        if song is None:
            return None
        song_value = db.library.get_song(song)
        if song_value is None:
            release_claim(db, song, self.worker_id)
            return None
        rates = [next(iter(onnx_cache.backbones.values())).preprocess_params.sample_rate]
        # The 32 kHz decode for the vibe vector rides along in the same pass, only for a song that needs one.
        if song_needs_vibe_vector(db, song, onnx_cache, fingerprint_stored=bool(stored_chromaprint(db, song))):
            rates.append(VIBE_SAMPLE_RATE)

        # A song with no source record has its file's lowpass measured in the same decode.
        measure = song_needs_source_record(db, song)

        def timed_decode() -> dict[int, LoadAudioMonoResult]:
            started = internal_ms().value
            try:
                return load_audio_mono_rates(song_value.path, rates, measure_cutoff=measure)
            finally:
                self._record_time("decode", internal_ms().value - started)

        return _NextSong(song, executor.submit(timed_decode))

    def _fill_lookahead(
        self,
        db: Database,
        executor: ThreadPoolExecutor,
        onnx_cache: ONNXModelCache | None,
        ahead: deque[_NextSong],
    ) -> None:
        """Claim and start decoding songs until PREFETCH_DEPTH are waiting, or no work is left."""
        while len(ahead) < PREFETCH_DEPTH:
            next_song = self._claim_and_prefetch(db, executor, onnx_cache)
            if next_song is None:
                return
            ahead.append(next_song)

    def _record_time(self, stage: str, ms: float) -> None:
        progress = getattr(self, "_progress", None)
        if isinstance(progress, _ProgressLog):
            progress.add_time(stage, ms)

    def _drop_prefetched(self, db: Database, next_song: _NextSong | None) -> None:
        """Release a song claimed ahead of time that will not be processed now."""
        from nomarr.components.workers.worker_discovery_comp import release_claim

        if next_song is None:
            return
        if not next_song.audio.cancel():
            with contextlib.suppress(Exception):
                next_song.audio.result(timeout=PREFETCH_SHUTDOWN_WAIT_S)
        try:
            release_claim(db, next_song.song, self.worker_id)
        except Exception:
            logger.warning("[%s] Failed to release prefetched claim", self.worker_id, exc_info=True)

    def run(self) -> None:
        """Run the worker preflight and claim-process loop until shutdown."""
        setup = self._preflight_and_connect()
        if setup is None:
            return
        from nomarr.components.ml.audio.ml_audio_comp import AudioLoadShutdownError
        from nomarr.components.workers.worker_discovery_comp import discover_and_claim_file, release_claim

        db, config = setup
        next_gpu_return_check = 0.0
        consecutive_errors, files_processed = 0, 0
        cache_warmed = False
        last_work_time: float | None = None
        onnx_cache: ONNXModelCache | None = None
        recovering_until: float | None = None
        idle_consecutive_polls = 0
        idle_frame_sent: bool = False
        idle_check_limiter = _IdleCheckLimiter()
        # Named at the OS level; with NOMARR_IO_THREAD_NICE they also take their own priority.
        io_nice = io_thread_nice()
        write_executor = ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix="db-write",
            initializer=thread_initializer(WRITE_THREAD_OS_NAME, io_nice),
        )
        pending_write: Future[None] | None = None
        prefetch_executor = ThreadPoolExecutor(
            max_workers=PREFETCH_DECODE_SLOTS,
            thread_name_prefix="audio-prefetch",
            initializer=thread_initializer(DECODE_THREAD_OS_NAME, io_nice),
        )
        ahead: deque[_NextSong] = deque()
        progress = _ProgressLog(self.worker_id)
        self._progress = progress

        try:
            while not self._stop_event.is_set():
                if recovering_until is not None:
                    if internal_s().value < recovering_until:
                        time.sleep(1.0)
                        continue
                    recovering_until = None
                    self._current_status = "healthy"
                    logger.info("[%s] Recovery window expired, resuming work", self.worker_id)

                audio: Future[dict[int, LoadAudioMonoResult]] | None = None
                song: SongIdentity | None
                if ahead:
                    song, audio = ahead.popleft()
                else:
                    logger.debug("[%s] Polling for work...", self.worker_id)
                    song = discover_and_claim_file(db, self.worker_id)
                if song is None:
                    idle_consecutive_polls += 1
                    if idle_consecutive_polls >= 3 and not idle_frame_sent:
                        self._send_idle_frame(True)
                        idle_frame_sent = True
                        logger.debug("[%s] Sent idle frame to main process", self.worker_id)
                    logger.debug("[%s] No work found, sleeping %.1fs", self.worker_id, IDLE_SLEEP_S)
                    onnx_cache, cache_warmed = self._evict_idle_cache(onnx_cache, last_work_time, cache_warmed)
                    if idle_check_limiter.due(internal_s().value):
                        _check_idle_pipeline_completion(db, self._health_pipe)
                    time.sleep(IDLE_SLEEP_S)
                    continue

                logger.debug("[%s] Work found: claimed file %s", self.worker_id, song.normalized_path)
                if idle_frame_sent:
                    self._send_idle_frame(False)
                    idle_frame_sent = False
                idle_consecutive_polls = 0
                idle_check_limiter.reset()  # first idle poll after work checks immediately
                last_work_time = internal_s().value
                loop_started = internal_ms().value
                if onnx_cache is not None and last_work_time >= next_gpu_return_check:
                    next_gpu_return_check = last_work_time + GPU_RETURN_CHECK_S
                    if self._can_return_to_gpu(db, onnx_cache):
                        logger.info("[%s] The GPU has room again; loading the models anew", self.worker_id)
                        onnx_cache.warm = False
                        onnx_cache, cache_warmed = None, False
                # The not-idle frame above (or, for a worker that never reported idle, the supervisor's
                # default) already tells the backfill to leave the GPU; the warm-up waits for that.
                if not cache_warmed:
                    if self._too_little_ram_to_load_models():
                        release_claim(db, song, self.worker_id)
                        self._current_status = "recovering"
                        recovering_until = internal_s().value + RESOURCE_EXHAUSTED_BACKOFF_S
                        continue
                    next_gpu_return_check = internal_s().value + GPU_RETURN_CHECK_S
                    logger.debug("[%s] Warming ONNX model cache...", self.worker_id)
                    onnx_cache = self._warm_onnx_cache(db, config)
                    if onnx_cache is None:
                        logger.warning("[%s] Cache warmup failed; releasing claim and will retry", self.worker_id)
                        release_claim(db, song, self.worker_id)
                        consecutive_errors += 1
                        if consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                            logger.error(
                                "[%s] Too many consecutive warmup failures (%d), shutting down",
                                self.worker_id,
                                consecutive_errors,
                            )
                            break
                        time.sleep(IDLE_SLEEP_S)
                        continue
                    cache_warmed = True

                started = internal_ms().value
                self._fill_lookahead(db, prefetch_executor, onnx_cache, ahead)
                self._record_time("claim_ahead", internal_ms().value - started)
                try:
                    pending_write, processed = self._process_claimed_file(
                        db, song, config, onnx_cache, pending_write, write_executor, audio
                    )
                    if processed:
                        files_processed += 1
                        consecutive_errors = 0
                        self._record_time("loop", internal_ms().value - loop_started)
                        progress.song_done(files_processed)
                except _LibraryUnavailableError as exc:
                    logger.warning("[%s] Library unavailable (%s); backing off", self.worker_id, exc)
                    self._current_status = "recovering"
                    recovering_until = internal_s().value + RESOURCE_EXHAUSTED_BACKOFF_S
                except AudioLoadShutdownError:
                    # The stop arrived before this song's audio was read: the song stays as it was.
                    release_claim(db, song, self.worker_id)
                    break
                except Exception as exc:
                    progress.song_failed()
                    consecutive_errors = self._handle_process_error(db, song, exc, consecutive_errors)
                    if consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                        break
        finally:
            while ahead:
                self._drop_prefetched(db, ahead.popleft())
            prefetch_executor.shutdown(wait=True, cancel_futures=True)
            write_stuck = False
            if pending_write is not None:
                try:
                    pending_write.result(timeout=WORKER_PENDING_WRITE_TIMEOUT_S)
                except TimeoutError:
                    write_stuck = True
                    logger.exception("[%s] Pending write did not finish during shutdown", self.worker_id)
                except Exception:
                    logger.exception("[%s] Pending write failed during shutdown", self.worker_id)
            # A write that already outlasted its bound is not waited for a second time.
            if write_stuck:
                write_executor.shutdown(wait=False, cancel_futures=True)
            else:
                write_executor.shutdown(wait=True)
            logger.info("[%s] Discovery worker stopping (processed %d files)", self.worker_id, files_processed)
            db.app.update_health(self.worker_id, status="stopping", last_seen=now_ms().value)
            try:
                from nomarr.components.ml.resources.ml_vram_coordinator_comp import release_worker_promises

                release_worker_promises(db, self.worker_id)
            except Exception:
                logger.warning("[%s] Failed to release VRAM promises on shutdown", self.worker_id, exc_info=True)
            from nomarr.components.ml.inference.ml_backbone_embed_comp import shutdown_backbone_pool
            from nomarr.components.ml.inference.ml_head_pipeline_comp import shutdown_head_pool

            shutdown_head_pool()
            shutdown_backbone_pool()
            if self._health_pipe is not None:
                with contextlib.suppress(OSError):
                    self._health_pipe.close()

    def stop(self) -> None:
        """Signal the worker to stop."""
        self._stop_event.set()


def create_discovery_worker(
    worker_index: int,
    db_hosts: str,
    db_password: str,
    processor_config: ProcessorConfig | dict[str, Any],
    stop_event: EventType | None = None,
    health_pipe: multiprocessing.connection.Connection | None = None,
    prefer_gpu: bool = True,
) -> DiscoveryWorker:
    """Create a discovery worker for the given index.

    ``processor_config`` may be a ``ProcessorConfig`` dataclass (the canonical
    form) or an already-serialized dict (e.g. a config reloaded from storage).
    ``asdict()`` only accepts dataclass instances, so a dict must be passed
    through unchanged — otherwise the worker restart path raises a TypeError
    that is caught and logged, silently leaving the worker dead.
    """
    worker_id = f"{DISCOVERY_WORKER_ID_PREFIX}{worker_index}"
    from dataclasses import asdict

    from nomarr.helpers.dto.processing_dto import ProcessorConfig

    if isinstance(processor_config, ProcessorConfig):
        processor_config_dict = asdict(processor_config)
    else:
        processor_config_dict = processor_config

    return DiscoveryWorker(
        worker_id=worker_id,
        db_hosts=db_hosts,
        db_password=db_password,
        processor_config_dict=processor_config_dict,
        stop_event=stop_event,
        health_pipe=health_pipe,
        prefer_gpu=prefer_gpu,
    )
