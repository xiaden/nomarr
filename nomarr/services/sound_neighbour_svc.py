"""The library-wide sound neighbour index: built in the background, cached on disk, kept in memory.

Building reads every song's stored vector (no models run) and compares every
pair, about two minutes for a large library, so it runs as a background task.
The cached index records which vectors it was built from; when songs are
added, re-analysed or removed, the old index keeps answering while a fresh
one is built.

It is self-maintained: when the index is missing, from another format or out of date, one
background build starts, at startup and whenever a request asks for the index. A build that
fails is retried by the policy in ``constants/retry_policy.py``, never in a tight loop.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from nomarr.components.ml.vectors.ml_sound_neighbour_comp import (
    SoundNeighbourIndex,
    build_sound_neighbour_index,
    load_sound_neighbour_index,
    save_sound_neighbour_index,
    sound_neighbour_file,
)
from nomarr.helpers.build_retry_helper import AutoBuildRetry
from nomarr.helpers.constants.user_errors import INDEX_BUILD_FAILED
from nomarr.helpers.exceptions import DAMAGED_CACHE_ERRORS, OutdatedCacheError
from nomarr.helpers.managed_task import ManagedTask

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from nomarr.persistence.db import Database
    from nomarr.services.background_tasks_svc import BackgroundTaskService

logger = logging.getLogger(__name__)

BUILD_TASK_ID = "curate:sound-neighbour-build"
# Every file this service writes into the shared cache directory (see sound_neighbour_file).
_CACHE_FILE_PATTERN = "sound-neighbours-*.npz"


@dataclass
class _Build:
    running: bool = False
    done: int = 0
    total: int = 0
    error: str | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)


class SoundNeighbourService:
    """Builds and serves the sound neighbour index for the playlist backbone."""

    def __init__(self, db: Database, bts: BackgroundTaskService, cache_dir: Path, backbone: Callable[[], str]) -> None:
        self._db = db
        self._bts = bts
        self._cache_dir = cache_dir
        self._backbone = backbone
        self._index: SoundNeighbourIndex | None = None
        self._load_lock = threading.Lock()
        self._build = _Build()
        self._stop = threading.Event()
        self._retry = AutoBuildRetry()

    def start_maintenance(self) -> None:
        """At startup, check the index in the background and start a build if it is missing or out of date."""

        def check() -> None:
            try:
                self.ensure_fresh()
            except Exception:  # a background convenience: never take the app down
                logger.warning("[sound] Checking the sound neighbour index at startup failed", exc_info=True)

        threading.Thread(target=check, name="sound-neighbour-startup", daemon=True).start()

    def get(self) -> SoundNeighbourIndex | None:
        """The index for the current backbone, loading the cached file if needed; ``None`` if never built."""
        backbone = self._backbone()
        with self._load_lock:
            if self._index is not None and self._index.backbone == backbone:
                return self._index
            path = sound_neighbour_file(self._cache_dir, backbone)
            if not path.exists():
                return None
            try:
                self._index = load_sound_neighbour_index(path)
            except OutdatedCacheError as outdated:
                logger.info("[sound] %s", outdated)
                return None
            except DAMAGED_CACHE_ERRORS:  # a damaged file
                logger.warning("[sound] Could not read %s; it will be rebuilt", path, exc_info=True)
                return None
            return self._index

    def is_stale(self, index: SoundNeighbourIndex) -> bool:
        """True when the backbone's vectors changed since *index* was built."""
        return self._db.ml.cold_vector_signature(index.backbone) != index.signature

    def ensure_fresh(self) -> SoundNeighbourIndex | None:
        """The index to answer with now, starting a rebuild when it is missing or out of date."""
        index = self.get()
        if index is None:
            # Nothing to build from (a new install, a cleared library): not an error, and not worth a build.
            if self._db.ml.cold_vector_signature(self._backbone()).count > 0 and self._retry.allowed():
                self.start_build(automatic=True)
        elif self.is_stale(index) and self._retry.allowed():
            self.start_build(automatic=True)
        return index

    def status(self) -> dict[str, Any]:
        """Whether an index is ready, how old it is, and the build's progress."""
        index = self.get()
        with self._build.lock:
            build = {
                "running": self._build.running,
                "done": self._build.done,
                "total": self._build.total,
                "error": self._build.error,
            }
        build["gave_up"] = self._retry.exhausted
        return {
            "ready": index is not None,
            "stale": index is not None and self.is_stale(index),
            "songs": len(index.songs) if index is not None else None,
            "built_at_ms": index.built_at_ms if index is not None else None,
            "build": build,
        }

    def start_build(self, *, automatic: bool = False) -> bool:
        """Rebuild the index in the background; False if a build is already running.

        A build someone asked for (not ``automatic``) starts the retry count again.
        """
        with self._build.lock:
            if self._build.running:
                return False
            self._build.running = True
            self._build.error = None
            self._build.done = self._build.total = 0
        if not automatic:
            self._retry.reset()
        self._stop.clear()
        try:
            self._bts.start_task(
                ManagedTask(task_id=BUILD_TASK_ID, fn=self._run_build, stop_event=self._stop, daemon=True)
            )
        except ValueError:
            with self._build.lock:
                self._build.running = False
            return False
        return True

    def stop(self) -> None:
        """Ask a running build to stop (it checks between blocks)."""
        self._stop.set()

    def stop_and_wait(self, timeout: float) -> bool:
        """Stop a running build and wait for it; False if it is still running after *timeout* seconds."""
        return self._bts.cancel_and_join(BUILD_TASK_ID, timeout)

    def discard(self) -> None:
        """Forget the built index, in memory and on disk, because the songs it describes are gone."""
        with self._load_lock:
            self._index = None
            for path in self._cache_dir.glob(_CACHE_FILE_PATTERN):
                path.unlink(missing_ok=True)
        logger.info("[sound] Sound neighbour index discarded")

    def _run_build(self) -> None:
        # Never raise: the task runner treats a task exception as fatal for the app.
        try:
            backbone = self._backbone()
            cold = self._db.ml.list_cold_vectors(backbone)

            def progress(done: int, total: int) -> None:
                with self._build.lock:
                    self._build.done, self._build.total = done, total

            index = build_sound_neighbour_index(
                cold.songs,
                cold.vectors,
                backbone,
                cold.signature,
                progress=progress,
                should_stop=self._stop.is_set,
            )
            path = sound_neighbour_file(self._cache_dir, backbone)
            save_sound_neighbour_index(path, index)
            with self._load_lock:
                self._index = index
            self._retry.reset()
            logger.info("[sound] Built sound neighbour index: %d songs -> %s", len(index.songs), path)
        except InterruptedError:
            logger.info("[sound] Sound neighbour index build stopped")
        except Exception:
            self._retry.record_failure()
            if self._retry.exhausted:
                logger.exception("[sound] Sound neighbour index build failed; giving up until someone presses Build")
            else:
                logger.exception("[sound] Sound neighbour index build failed; it will be retried")
            with self._build.lock:
                self._build.error = INDEX_BUILD_FAILED
        finally:
            with self._build.lock:
                self._build.running = False
