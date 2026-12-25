"""Text search's vibe vectors: made for songs that lack one, in the background, by the application itself.

New songs get their vibe vector during analysis (``process_file_workflow``). This service covers the
rest: songs analysed before text search existed, and every song when the vibe model changes. It
looks for songs with no vector made by the installed model and makes them in the background, in a
process of its own (``VibeBackfillWorker``): on the GPU when there is room and no analysis is running,
otherwise on the CPU. While analysis workers have work the process is not running at all, so the GPU
and the CPU are theirs; the run is then "waiting for analysis" and goes on by itself with its progress
kept. The service supervises the process in its background task: it starts it, counts what it reports,
ends it, and moves the new vectors to the searchable tier as it goes.

It is a step of the pipeline ("Prepare search"), so it starts by itself: at startup, every
``VIBE_MAINTENANCE_SECONDS`` while the analysis workers are idle, and whenever a request finds songs
missing. A run that fails is retried by the policy in ``constants/retry_policy.py``, never in a tight
loop. Pressing Stop ends the run and keeps automatic runs off until a person presses Continue, which
also starts the retry count again. That choice (``BackfillMode``) is stored, so a restart keeps it.
While the stored value cannot be read nothing starts by itself, since a person may have stopped it;
the next look reads it again.

Songs whose file cannot be read are remembered by path, so they are not tried again at once and
are not counted as missing; they are tried again after ``VIBE_UNREADABLE_RETRY_SECONDS`` and by
every Continue. A run that made no vector and could not read songs whose library folder is really
unavailable (missing, cannot be listed, or empty, as an unmounted disk leaves it) is a failure that goes
through the retry policy, and its songs are not remembered; any number of unreadable songs in an available
library is remembered, not a failure.

The text encoder is about 757 MB: it is read on the first search and given back after
``TEXT_ENCODER_IDLE_SECONDS`` without one.
"""

from __future__ import annotations

import logging
import multiprocessing
import threading
import time
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import TYPE_CHECKING, Any, Protocol

from nomarr.components.ml.resources.ml_vram_coordinator_comp import release_worker_promises
from nomarr.components.ml.text_search.ml_vibe_text_comp import VibeTextEncoder, find_vibe_model
from nomarr.helpers.build_retry_helper import AutoBuildRetry
from nomarr.helpers.constants.text_search import (
    MUSIC_PROMPTS,
    STORED_BACKFILL_MODES,
    TALK_MARGIN,
    TALK_PROMPTS,
    TEXT_ENCODER_IDLE_SECONDS,
    VIBE_BACKBONE,
    VIBE_BACKFILL_EXIT_SECONDS,
    VIBE_BACKFILL_POLL_SECONDS,
    VIBE_BACKFILL_PROMOTE_EVERY,
    VIBE_BACKFILL_QUIET_SECONDS,
    VIBE_BACKFILL_STOP_GRACE_SECONDS,
    VIBE_BACKFILL_WORKER_ID,
    VIBE_MAINTENANCE_SECONDS,
    VIBE_TEXT_THREADS,
    VIBE_UNREADABLE_RETRY_SECONDS,
    BackfillMode,
)
from nomarr.helpers.constants.user_errors import VIBE_BACKFILL_FAILED
from nomarr.helpers.managed_task import ManagedTask
from nomarr.helpers.time_helper import internal_ms, internal_s
from nomarr.services.workers.vibe_backfill_worker import Final, FinalKind, SongDone, VibeBackfillWorker
from nomarr.workflows.processing.backfill_vibe_vectors_wf import VibeOutcome

if TYPE_CHECKING:
    from collections.abc import Callable, Collection
    from multiprocessing.connection import Connection
    from multiprocessing.synchronize import Event as EventType

    import numpy as np

    from nomarr.components.ml.text_search.ml_vibe_text_comp import VibeModelFiles
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.helpers.dataclasses.vector_dataclass import ColdVectorSignature, MissingVectors
    from nomarr.persistence.db import Database
    from nomarr.services.background_tasks_svc import BackgroundTaskService

logger = logging.getLogger(__name__)

BACKFILL_TASK_ID = "text-search:vibe-backfill"


class _ChildProcess(Protocol):
    """What the supervisor needs of the backfill process (a ``VibeBackfillWorker``, or a stand-in in tests)."""

    @property
    def exitcode(self) -> int | None: ...

    def is_alive(self) -> bool: ...

    def join(self, timeout: float | None = None) -> None: ...

    def terminate(self) -> None: ...

    def kill(self) -> None: ...


#: Starts a backfill process that skips the given paths and ends when the event is set, and returns it with the end
#: of the pipe its messages (``SongDone``, ``Final``) arrive on.
type ChildFactory = Callable[[Collection[str], EventType], tuple[_ChildProcess, Connection]]


class _Outcome(Enum):
    """How one backfill process ended."""

    FINISHED = "finished"  # no song is left that it may try
    STOPPED = "stopped"  # the run was stopped
    ANALYSIS = "analysis"  # ended because analysis workers have work; start another when they are idle
    GPU_RETRY = "gpu_retry"  # it worked on the CPU long enough; start another to try the GPU again


def _from_final(final: Final) -> _Outcome | str:
    """How the process ended according to its last message; a failure is the message for a person."""
    if final.kind is FinalKind.FAILED:
        return final.message or "The vibe backfill process failed; see the log."
    return {
        FinalKind.FINISHED: _Outcome.FINISHED,
        FinalKind.STOPPED: _Outcome.STOPPED,
        FinalKind.GPU_RETRY: _Outcome.GPU_RETRY,
    }[final.kind]


def _died_message(exitcode: int | None) -> str:
    """What to tell a person when the process ended without a last message."""
    if exitcode is not None and exitcode < 0:
        return f"The vibe backfill process was killed by signal {-exitcode} (out of memory?); see the log."
    return f"The vibe backfill process ended unexpectedly (exit code {exitcode}); see the log."


class _Promoter:
    """Moves new vibe vectors to the searchable tier, one move at a time, on a thread of its own.

    Building the index can take minutes; run inline it would stop the supervisor from reading messages, from
    stopping the process and from giving way to analysis.
    """

    def __init__(self, db: Database) -> None:
        self._db = db
        self._thread: threading.Thread | None = None
        self._since = 0  # vectors made since a promotion was started

    def made(self) -> None:
        """A vector was made; start a promotion when enough were and none is running."""
        self._since += 1
        if self._since >= VIBE_BACKFILL_PROMOTE_EVERY and (self._thread is None or not self._thread.is_alive()):
            self._since = 0
            self._thread = threading.Thread(target=self._promote, name="text-search-promotion", daemon=True)
            self._thread.start()

    def finish(self) -> None:
        """On every way out of a run: wait for a running promotion, then move whatever is left."""
        if self._thread is not None:
            self._thread.join()
        self._promote()

    def _promote(self) -> None:
        """A failure is only logged."""
        try:
            self._db.ml.index_backbone_embeddings(VIBE_BACKBONE)
        except Exception:
            logger.warning("[text-search] Moving new vibe vectors to the searchable tier failed", exc_info=True)


@dataclass
class _Backfill:
    running: bool = False
    waiting_for_analysis: bool = False  # running, but the process is not: analysis workers have work
    done: int = 0
    total: int = 0
    skipped: int = 0
    error: str | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)


class TextSearchService:
    """Owns the vibe model's files, the text encoder, and the backfill of song vectors."""

    def __init__(
        self,
        db: Database,
        bts: BackgroundTaskService,
        models_dir: Callable[[], str],
        clock: Callable[[], float] = lambda: internal_s().value,
        is_analysis_active: Callable[[], bool] = lambda: False,
        child_factory: ChildFactory | None = None,
    ) -> None:
        """Set up the service.

        *is_analysis_active* says whether analysis workers have work (the backfill gives way to them).
        *child_factory* starts the backfill process; tests give a stand-in, the application the real one.
        """
        self._db = db
        self._is_analysis_active = is_analysis_active
        self._child_factory = child_factory or self._start_worker
        self._clock = clock
        self._bts = bts
        self._models_dir = models_dir
        self._backfill = _Backfill()
        self._stop = threading.Event()
        self._mode = BackfillMode.ON  # changed under ``self._backfill.lock``; automatic starts need ON
        self._mode_known = False  # the stored choice was read, or a person made one: automatic starts need it
        self._closing = threading.Event()  # set once, when the application shuts down
        # Serializes the database writes of the mode: each write stores the in-memory mode as it is when the
        # write holds this lock, so the last write always matches the last in-memory change.
        self._mode_write_lock = threading.Lock()
        self._paused = False  # set while a library clear or removal runs; no start of any kind is accepted
        self._retry = AutoBuildRetry()
        self._unreadable: dict[str, float] = {}  # stored path -> when its file could not be read
        self._unreadable_lock = threading.Lock()
        self._encoder: VibeTextEncoder | None = None
        self._encoder_tag: str | None = None
        self._encoder_lock = threading.Lock()
        self._idle_timer: threading.Timer | None = None
        self._talk_lock = threading.Lock()  # one computation of the talk set at a time
        self._prompt_vectors: dict[str, tuple[list[list[float]], list[list[float]]]] = {}  # model tag -> vectors
        self._talk_key: tuple[str, ColdVectorSignature] | None = None
        self._talk: frozenset[SongIdentity] = frozenset()

    # ── the model ─────────────────────────────────────────────

    def files(self) -> VibeModelFiles | None:
        """The installed vibe model, or ``None`` (text search is then off)."""
        return find_vibe_model(self._models_dir())

    def embed_query(self, query: str) -> np.ndarray:
        """The vector of a typed description (loads the text encoder on first use).

        Raises:
            RuntimeError: the vibe model is not installed.

        """
        files = self.files()
        if files is None:
            msg = "Text search is not available: the vibe model is not installed."
            raise RuntimeError(msg)
        with self._encoder_lock:
            if self._encoder is None or self._encoder_tag != files.tag:
                # First use, or the model files changed: a new encoder (and an empty recent-query cache).
                if self._encoder is not None:
                    self._encoder.unload()
                self._encoder = VibeTextEncoder(files, VIBE_TEXT_THREADS)
                self._encoder_tag = files.tag
            encoder = self._encoder
        try:
            return encoder.embed_query(query)
        finally:
            self._restart_idle_timer()

    def talk_songs(self) -> frozenset[SongIdentity]:
        """Songs that are recordings of people talking: closer to descriptions of talk than to descriptions of music.

        A song is talk when its best similarity to ``TALK_PROMPTS`` is more than ``TALK_MARGIN`` above its best
        similarity to ``MUSIC_PROMPTS``, in the vibe space (``VectorRepo.talk_songs``). Only songs whose vector was
        made by the installed model count. The prompt vectors are made once per model version and kept for the
        life of the process; the set is kept until the model or the vibe vectors change, and one computation runs
        at a time.

        The set is empty, without loading the text encoder, when the model is not installed or no song has a
        vector. A failure of the model is logged and also gives the empty set, so a playlist is never refused for
        it; database errors propagate.
        """
        files = self.files()
        if files is None:
            return frozenset()
        with self._talk_lock:
            signature = self._db.ml.cold_vector_signature(VIBE_BACKBONE)
            if signature.count <= 0:
                return frozenset()
            key = (files.tag, signature)
            if key == self._talk_key:
                return self._talk
            vectors = self._prompt_vectors.get(files.tag)
            if vectors is None:
                try:
                    vectors = (
                        [self.embed_query(prompt).tolist() for prompt in TALK_PROMPTS],
                        [self.embed_query(prompt).tolist() for prompt in MUSIC_PROMPTS],
                    )
                except Exception:
                    logger.exception("[text-search] Could not embed the talk descriptions; no song is left out as talk")
                    return frozenset()
                self._prompt_vectors = {files.tag: vectors}
            talk = self._db.ml.talk_songs(VIBE_BACKBONE, files.tag, vectors[0], vectors[1], TALK_MARGIN)
            self._talk_key, self._talk = key, talk
            return talk

    def _restart_idle_timer(self) -> None:
        """(Re)start the countdown after which an idle encoder gives its memory back."""
        timer = threading.Timer(TEXT_ENCODER_IDLE_SECONDS, self._unload_encoder)
        timer.daemon = True  # a pending unload must not keep the process alive
        with self._encoder_lock:
            if self._idle_timer is not None:
                self._idle_timer.cancel()
            self._idle_timer = timer
        timer.start()

    def _unload_encoder(self) -> None:
        """Give the encoder's memory back; a query in flight finishes first (the encoder's own lock)."""
        with self._encoder_lock:
            encoder = self._encoder
            self._idle_timer = None
        if encoder is not None:
            encoder.unload()
            logger.info("[text-search] Text encoder unloaded after being idle")

    # ── self-maintenance ──────────────────────────────────────

    def start_maintenance(self) -> None:
        """Keep every song's vector current in the background, from startup until the application shuts down."""

        def maintain() -> None:
            self.maintain_once(at_startup=True)
            while not self._closing.wait(VIBE_MAINTENANCE_SECONDS):
                self.maintain_once()

        threading.Thread(target=maintain, name="text-search-maintenance", daemon=True).start()

    def maintain_once(self, *, at_startup: bool = False) -> None:
        """Look once for songs without a current vector and start a run when it may; never raises.

        A backfill process of a previous crash may have left its GPU memory promise behind: at startup it is
        cleared before a run starts, and vectors of an older model go. While songs are analysed nothing is
        looked for: they get their vector in the analysis.
        """
        try:
            if not self._mode_known:
                self._load_mode()
            if at_startup:
                release_worker_promises(self._db, VIBE_BACKFILL_WORKER_ID)
                self._drop_other_model_vectors()
            if not self._is_analysis_active():
                self.ensure_fresh()
        except Exception:  # a background convenience: never take the app down
            logger.warning("[text-search] Looking for songs without a vibe vector failed", exc_info=True)

    def _load_mode(self) -> None:
        """Read the stored choice; nothing stored or an unknown value is the default, on."""
        try:
            stored = self._db.app.get_text_search_mode()
        except Exception:
            logger.warning("[text-search] Could not read whether text search was stopped", exc_info=True)
            return
        mode = BackfillMode.ON
        if isinstance(stored, str) and stored in STORED_BACKFILL_MODES:
            mode = BackfillMode(stored)
        elif stored is not None:
            logger.warning("[text-search] The stored backfill mode %r is not known; using the default", stored)
        with self._backfill.lock:
            if not self._mode_known:  # a person's choice made meanwhile stands
                self._mode = mode
                self._mode_known = True

    def _store_mode(self) -> None:
        """Keep the in-memory mode across restarts; a failed write is logged and the in-memory mode stands.

        Writes are serialized and each stores the mode current at write time, so two requests that
        overlap (Continue and Stop) cannot leave the database different from memory.
        """
        with self._mode_write_lock:
            mode = self._mode
            try:
                self._db.app.set_text_search_mode(mode)
            except Exception:
                logger.warning("[text-search] Could not store the backfill mode %s", mode.value, exc_info=True)

    def _drop_other_model_vectors(self) -> int:
        """Delete vibe vectors made by another model version, so search and ``ready`` see current ones only."""
        files = self.files()
        if files is None:
            return 0
        removed = self._db.ml.remove_vectors_of_other_models(VIBE_BACKBONE, files.tag)
        if removed:
            logger.info("[text-search] Removed %d vibe vectors made by an older model version", removed)
        return removed

    def ensure_fresh(self) -> int:
        """Songs still missing a current vector; starts the backfill when there are some and it may run."""
        files = self.files()
        if files is None:
            return 0
        missing = sum(library.missing for library in self._count(files.tag))
        self._nudge(missing)
        return missing

    def _remembered_paths(self) -> list[str]:
        """Paths of songs remembered as unreadable; entries older than the retry time are forgotten first."""
        now = self._clock()
        with self._unreadable_lock:
            for path in [p for p, at in self._unreadable.items() if now - at >= VIBE_UNREADABLE_RETRY_SECONDS]:
                del self._unreadable[path]
            return list(self._unreadable)

    def _count(self, model_tag: str) -> tuple[MissingVectors, ...]:
        """Per library that lacks any: songs an automatic run will still try, and those remembered as unreadable."""
        return self._db.ml.count_songs_missing_vector(VIBE_BACKBONE, model_tag, self._remembered_paths())

    def _nudge(self, missing: int) -> None:
        if missing > 0 and self._retry.allowed():
            self.start_backfill(automatic=True)

    def discard(self) -> None:
        """Forget what was learned about the old songs (after a library clear or removal); nothing may be running."""
        with self._unreadable_lock:
            self._unreadable.clear()
        self._retry.reset()
        with self._backfill.lock:
            if not self._backfill.running:
                self._backfill.done = self._backfill.total = self._backfill.skipped = 0
                self._backfill.error = None

    def readiness(self) -> tuple[bool, bool]:
        """``(installed, ready)``: the cheap check a search needs (no count of missing songs)."""
        if self.files() is None:
            return False, False
        return True, self._db.ml.embedding_counts(VIBE_BACKBONE).cold_count > 0

    def status(self, *, nudge: bool = False) -> dict[str, Any]:
        """Whether text search is installed, how many songs lack a vector, and the backfill's progress.

        ``missing`` counts songs without a current vector that an automatic run will still try;
        ``unreadable`` counts those whose file could not be read (not in ``missing``). ``libraries`` has
        both for each library that lacks any. The songs are counted once per call; with *nudge* the backfill is started when it may run.
        """
        files = self.files()
        libraries = self._count(files.tag) if files is not None else ()
        missing = sum(library.missing for library in libraries)
        if nudge and files is not None:
            self._nudge(missing)
        with self._backfill.lock:
            build: dict[str, Any] = {
                "running": self._backfill.running,
                "waiting_for_analysis": self._backfill.waiting_for_analysis,
                "done": self._backfill.done,
                "total": self._backfill.total,
                "skipped": self._backfill.skipped,
                "error": self._backfill.error,
            }
        mode = self._mode
        build["mode"] = mode.value
        # Automatic runs and retries exist only in mode ON; after a Stop none is waiting or given up on.
        build["gave_up"] = mode is BackfillMode.ON and self._retry.exhausted
        # Nothing missing means no retry will start (a run starts only for missing songs).
        build["waiting_retry"] = (
            mode is BackfillMode.ON and missing > 0 and self._retry.failures > 0 and not self._retry.exhausted
        )
        if files is None:
            return {
                "installed": False,
                "ready": False,
                "missing": 0,
                "unreadable": 0,
                "with_vector": 0,
                "libraries": [],
                "build": build,
            }
        counts = self._db.ml.embedding_counts(VIBE_BACKBONE)
        return {
            "installed": True,
            "ready": counts.cold_count > 0,
            "missing": missing,
            "unreadable": sum(library.unreadable for library in libraries),
            "with_vector": counts.cold_count + counts.hot_count,
            "libraries": [asdict(library) for library in libraries],
            "build": build,
        }

    def start_backfill(self, *, automatic: bool = False) -> bool:
        """Make the missing vectors in the background; False if it is already running or the model is not installed.

        A run someone asked for (not ``automatic``) is a Continue: it starts the retry count again, turns the
        mode on and stores it. An automatic start is refused after a Stop, and while the stored choice is not
        known. No start is accepted while paused or once the application shuts down, and a refused Continue
        leaves the mode alone.
        """
        if self._refuses(automatic=automatic) or self.files() is None:
            return False
        # The mode, the flag, the stop event and the task's registration change under one hold of the lock,
        # so pause() and stop_by_person() either come first (no start) or after the task exists (they stop it).
        with self._backfill.lock:
            if self._refuses(automatic=automatic):
                return False
            if not automatic:
                self._mode = BackfillMode.ON
                self._mode_known = True
                # A Continue pressed while a stopping run is still ending starts no run here, but the mode is on and
                # the retry count fresh, so the next status poll starts one as soon as that run has ended.
                self._retry.reset()
            started = False
            if not self._backfill.running:
                self._backfill.running = True
                self._backfill.error = None
                self._backfill.waiting_for_analysis = False
                self._backfill.done = self._backfill.total = self._backfill.skipped = 0
                if not automatic:
                    with self._unreadable_lock:
                        self._unreadable.clear()
                self._stop.clear()
                try:
                    self._bts.start_task(
                        ManagedTask(task_id=BACKFILL_TASK_ID, fn=self._run_backfill, stop_event=self._stop, daemon=True)
                    )
                    started = True
                except ValueError:
                    self._backfill.running = False
        if not automatic:
            self._store_mode()  # outside the lock; a failed write does not undo the run
        return started

    def _refuses(self, *, automatic: bool) -> bool:
        """Whether no run may start now."""
        if self._paused or self._closing.is_set():
            return True
        return automatic and not (self._mode_known and self._mode is BackfillMode.ON)

    def signal_stop(self) -> None:
        """Tell a running backfill to stop, without waiting (the application is shutting down).

        The application calls this first, so the process ends while the analysis workers are being stopped, and
        :meth:`stop` last, to wait for it. No run starts after it.
        """
        with self._backfill.lock:
            self._closing.set()
            self._stop.set()

    def stop(self) -> None:
        """Stop a running backfill and wait for its process to end (the application is shutting down).

        The wait is bounded by the process's grace time plus its being killed, so it cannot hold the shutdown longer
        than that even when the run is promoting vectors (that thread is a daemon). The database must still be usable.
        """
        self.signal_stop()
        self._bts.cancel_and_join(BACKFILL_TASK_ID, VIBE_BACKFILL_STOP_GRACE_SECONDS + 5.0)

    def stop_by_person(self) -> None:
        """A person pressed Stop: stop the run now, keep automatic runs off until Continue, then store it.

        The mode and the stop signal change before the database write, so a slow database delays neither.
        """
        with self._backfill.lock:
            self._mode = BackfillMode.STOPPED
            self._mode_known = True
            self._stop.set()
        self._store_mode()

    def pause(self) -> None:
        """Accept no start, automatic or by a person, until :meth:`resume`; a run in progress is stopped separately.

        Called before :meth:`stop_and_wait` by a library clear or removal, so the status poll cannot start a
        run in the middle of it. The mode is left as it is.
        """
        with self._backfill.lock:
            self._paused = True

    def resume(self) -> None:
        """Accept starts again after :meth:`pause`."""
        with self._backfill.lock:
            self._paused = False

    def stop_and_wait(self, timeout: float) -> bool:
        """Stop a running backfill and wait for it; False if it is still running after *timeout* seconds.

        The process gets ``VIBE_BACKFILL_STOP_GRACE_SECONDS`` to finish its song, then is killed, and the vectors
        made are moved to the searchable tier: well inside the 60 seconds the library admin waits.
        """
        return self._bts.cancel_and_join(BACKFILL_TASK_ID, timeout)

    # ── the run ──────────────────────────────────────────────

    def _run_backfill(self) -> None:
        """The task's body: supervise backfill processes until no song is left, a stop, or a failure."""
        # Never raise: the task runner treats a task exception as fatal for the app.
        promoter = _Promoter(self._db)
        try:
            files = self.files()
            if files is None:
                return
            self._drop_other_model_vectors()
            with self._backfill.lock:
                self._backfill.total = sum(library.missing for library in self._count(files.tag))
            skip = set(self._remembered_paths())  # not tried again in this run
            unreadable: set[str] = set()  # this run's songs whose file could not be read
            failure = self._supervise(skip, unreadable, promoter)
            if failure is not None:
                self._fail(failure)
            elif self._stop.is_set():
                logger.info("[text-search] Vibe backfill stopped after %d songs", self._backfill.done)
            else:
                now = self._clock()
                with self._unreadable_lock:
                    self._unreadable.update(dict.fromkeys(unreadable, now))
                self._retry.reset()
                logger.info("[text-search] Vibe backfill finished: %d songs", self._backfill.done)
        except Exception:
            self._fail(VIBE_BACKFILL_FAILED, log_traceback=True)
        finally:
            promoter.finish()
            with self._backfill.lock:
                self._backfill.running = False
                self._backfill.waiting_for_analysis = False

    def _supervise(self, skip: set[str], unreadable: set[str], promoter: _Promoter) -> str | None:
        """Run one backfill process after another; ``None`` when the run ended well or was stopped, else why it failed.

        A process is ended when analysis starts and a new one is started when the analysis workers are idle again,
        or when the old one asks to try the GPU again. What the processes report adds up.
        """
        gave_way = False
        while True:
            if not self._wait_for_analysis_to_end(quiet_first=gave_way):
                return None
            outcome = self._run_child(skip, unreadable, promoter)
            if outcome is _Outcome.FINISHED or outcome is _Outcome.STOPPED:
                return None
            if isinstance(outcome, str):
                return outcome
            gave_way = outcome is _Outcome.ANALYSIS

    def _wait_for_analysis_to_end(self, *, quiet_first: bool = False) -> bool:
        """Wait while analysis workers have work; False if a stop came meanwhile.

        Once analysis has had work (seen now, or *quiet_first* because it just ended a process), the workers must
        stay idle ``VIBE_BACKFILL_QUIET_SECONDS`` before this returns, so a scan that trickles in one song at a
        time does not start and end a process again and again.
        """
        try:
            seen_active = quiet_first
            idle_since: float | None = None
            while True:
                if self._is_analysis_active():
                    seen_active = True
                    idle_since = None
                    with self._backfill.lock:
                        self._backfill.waiting_for_analysis = True
                else:
                    now = internal_ms().value / 1000
                    idle_since = now if idle_since is None else idle_since
                    if not seen_active or now - idle_since >= VIBE_BACKFILL_QUIET_SECONDS:
                        return not self._stop.is_set()
                    with self._backfill.lock:
                        self._backfill.waiting_for_analysis = True
                if self._stop.wait(VIBE_BACKFILL_POLL_SECONDS):
                    return False
        finally:
            with self._backfill.lock:
                self._backfill.waiting_for_analysis = False

    def _run_child(self, skip: set[str], unreadable: set[str], promoter: _Promoter) -> _Outcome | str:
        """One backfill process, from start to its end; returns how it ended, or a message for a failure."""
        stop = multiprocessing.Event()
        child, conn = self._child_factory(sorted(skip), stop)
        final: Final | None = None
        outcome: _Outcome | str | None = None
        try:
            while outcome is None:
                final = self._pump(conn, skip, unreadable, promoter) or final
                if final is not None:
                    outcome = _from_final(final)
                elif self._stop.is_set():
                    outcome = _Outcome.STOPPED
                elif self._is_analysis_active():
                    outcome = _Outcome.ANALYSIS
                elif not child.is_alive():
                    final = self._pump(conn, skip, unreadable, promoter)  # what it sent just before it ended
                    outcome = _from_final(final) if final is not None else _died_message(child.exitcode)
                else:
                    conn.poll(VIBE_BACKFILL_POLL_SECONDS)
        finally:
            self._end_child(
                child,
                conn,
                stop,
                sent_last_message=final is not None,
                skip=skip,
                unreadable=unreadable,
                promoter=promoter,
            )
        return outcome

    def _pump(self, conn: Connection, skip: set[str], unreadable: set[str], promoter: _Promoter) -> Final | None:
        """Take every message that has arrived: count the songs, and return the last message if it came."""
        final: Final | None = None
        try:
            while conn.poll():
                message = conn.recv()
                if isinstance(message, Final):
                    final = message
                elif isinstance(message, SongDone):
                    self._count_song(message, skip, unreadable, promoter)
        except EOFError, OSError:
            time.sleep(0.05)  # the process closed its end and is going; its exit tells what happened
        return final

    def _count_song(self, message: SongDone, skip: set[str], unreadable: set[str], promoter: _Promoter) -> None:
        if message.outcome is VibeOutcome.MADE:
            with self._backfill.lock:
                self._backfill.done += 1
            promoter.made()
            return
        skip.add(message.path)
        if message.outcome is VibeOutcome.UNREADABLE:
            unreadable.add(message.path)
        with self._backfill.lock:
            self._backfill.skipped += 1

    def _end_child(
        self,
        child: _ChildProcess,
        conn: Connection,
        stop: EventType,
        *,
        sent_last_message: bool,
        skip: set[str],
        unreadable: set[str],
        promoter: _Promoter,
    ) -> None:
        """Make sure the process is gone, count what it still sent, and only then release its GPU memory promise.

        A process that sent its last message leaves at once and gets ``VIBE_BACKFILL_EXIT_SECONDS``; one that was
        told to stop gets ``VIBE_BACKFILL_STOP_GRACE_SECONDS`` to finish its song. Then it is killed: each vector
        is committed on its own, so nothing made is lost.
        """
        stop.set()
        wait = VIBE_BACKFILL_EXIT_SECONDS if sent_last_message else VIBE_BACKFILL_STOP_GRACE_SECONDS
        deadline = internal_ms().value / 1000 + wait
        while child.is_alive() and internal_ms().value / 1000 < deadline:
            self._pump(conn, skip, unreadable, promoter)  # a process blocked on a full pipe could not finish
            child.join(min(VIBE_BACKFILL_POLL_SECONDS, max(0.0, deadline - internal_ms().value / 1000)))
        for end in (child.terminate, child.kill):
            if child.is_alive():
                end()
                child.join(1.0)
        self._pump(conn, skip, unreadable, promoter)
        conn.close()
        if child.is_alive():
            logger.error("[text-search] The vibe backfill process cannot be ended; its GPU memory stays promised")
            return
        try:
            release_worker_promises(self._db, VIBE_BACKFILL_WORKER_ID)
        except Exception:
            logger.warning("[text-search] Could not release the vibe backfill's GPU promise", exc_info=True)

    def _start_worker(self, skip: Collection[str], stop: EventType) -> tuple[_ChildProcess, Connection]:
        """Start the real backfill process (spawned, with single-threaded BLAS like the analysis workers)."""
        from nomarr.services.workers.discovery_worker import worker_thread_env

        receive, send = multiprocessing.Pipe(duplex=False)
        worker = VibeBackfillWorker(self._db._url, self._models_dir(), skip, stop, send)
        with worker_thread_env():
            worker.start()
        send.close()  # the process has its own end; ours must go so that its exit shows as end of file here
        return worker, receive

    def _fail(self, message: str, *, log_traceback: bool = False) -> None:
        """A run failed: the retry policy decides when the next automatic one may start."""
        self._retry.record_failure()
        outcome = "giving up until someone presses Try again" if self._retry.exhausted else "it will be retried"
        log = logger.exception if log_traceback else logger.error
        log("[text-search] Vibe backfill failed; %s: %s", outcome, message)
        with self._backfill.lock:
            self._backfill.error = message
