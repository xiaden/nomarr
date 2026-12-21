"""Library-wide section indexes: built in the background, cached on disk, kept in memory.

One index per backbone, built at that backbone's current section threshold
(Research -> Embeddings). Building reads every processed song's stored embedding
stream (no models run) and takes minutes on a large library, so it runs as a
background task; the result is cached to ``<cache_dir>/sections-<backbone>-<T>.npz``
and loaded into memory on first use. Changing a threshold makes the matching file
the one asked for, so a rebuild is needed before that backbone can be used.
"""

from __future__ import annotations

import logging
import pickle
import threading
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from nomarr.components.ml.segmentation.ml_mood_index_comp import (
    BACKBONE as MOOD_BACKBONE,
)
from nomarr.components.ml.segmentation.ml_mood_index_comp import (
    MoodIndex,
    build_mood_index,
    load_mood_index,
    mood_index_file,
    save_mood_index,
)
from nomarr.components.ml.segmentation.ml_mood_subspace_comp import (
    MoodSubspaceIndex,
    build_mood_subspace_index,
    load_mood_subspace_index,
    mood_subspace_file,
    save_mood_subspace_index,
)
from nomarr.components.ml.segmentation.ml_section_index_comp import (
    SectionIndexInfo,
    build_section_index,
    index_file,
    load_section_index,
    save_section_index,
)
from nomarr.helpers.constants.section_thresholds import SECTION_THRESHOLDS
from nomarr.helpers.exceptions import OutdatedCacheError
from nomarr.helpers.managed_task import ManagedTask

if TYPE_CHECKING:
    from pathlib import Path

    from nomarr.components.ml.segmentation.ml_section_similarity_comp import SectionIndex
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.db import Database
    from nomarr.services.background_tasks_svc import BackgroundTaskService

logger = logging.getLogger(__name__)

BUILD_TASK_ID = "research:section-index-build"
# Every file this service writes into the shared cache directory (see index_file, mood_index_file, mood_subspace_file).
_CACHE_FILE_PATTERNS = ("sections-*.npz", "moods-*.npz", "mood-subspace-*.npz")


@dataclass
class LoadedIndex:
    """An index in memory, with each song's position for looking up its own sections."""

    info: SectionIndexInfo
    keys: list[SongIdentity]
    index: SectionIndex
    position: dict[SongIdentity, int]


@dataclass
class _Build:
    running: bool = False
    backbone: str | None = None
    done: int = 0
    total: int = 0
    error: str | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)


class SectionIndexService:
    """Builds and serves the per-backbone section indexes."""

    def __init__(
        self, db: Database, bts: BackgroundTaskService, cache_dir: Path, models_dir: str | None = None
    ) -> None:
        self._db = db
        self._bts = bts
        self._cache_dir = cache_dir
        self._models_dir = models_dir  # needed for the mood index (head discovery)
        self._loaded: dict[str, LoadedIndex] = {}
        self._mood: MoodIndex | None = None
        self._subspace: MoodSubspaceIndex | None = None
        self._load_lock = threading.Lock()
        self._build = _Build()
        self._stop = threading.Event()

    def preload(self) -> None:
        """Load every cached index in the background, so the first comparison doesn't wait on disk."""

        def load_all() -> None:
            try:
                self.get_mood()
            except Exception:  # a background convenience: never take the app down
                logger.warning("[sections] Preloading the mood index failed", exc_info=True)
            try:
                self.get_mood_subspace()
            except Exception:  # a background convenience: never take the app down
                logger.warning("[sections] Preloading the mood subspace index failed", exc_info=True)
            for backbone in SECTION_THRESHOLDS:
                try:
                    self.get(backbone)
                except Exception:  # a background convenience: never take the app down
                    logger.warning("[sections] Preloading %s failed", backbone, exc_info=True)

        threading.Thread(target=load_all, name="section-index-preload", daemon=True).start()

    def get(self, backbone: str) -> LoadedIndex | None:
        """The backbone's index at its current threshold, loading the cached file if needed."""
        threshold = SECTION_THRESHOLDS.get(backbone)
        if threshold is None:
            return None
        with self._load_lock:
            loaded = self._loaded.get(backbone)
            if loaded is not None and loaded.info.threshold == threshold:
                return loaded
            path = index_file(self._cache_dir, backbone, threshold)
            if not path.exists():
                return None
            try:
                info, keys, index = load_section_index(path)
            except OutdatedCacheError as outdated:
                logger.info("[sections] %s", outdated)
                return None
            except (OSError, ValueError, KeyError, pickle.UnpicklingError):  # a damaged file reads as a bad pickle
                logger.warning("[sections] Could not read %s; rebuild it", path, exc_info=True)
                return None
            loaded = LoadedIndex(info, keys, index, {key: i for i, key in enumerate(keys)})
            self._loaded[backbone] = loaded
            return loaded

    def get_mood(self) -> MoodIndex | None:
        """The mood index at musicnn's current section threshold, loading the cached file if needed."""
        threshold = SECTION_THRESHOLDS.get(MOOD_BACKBONE)
        if threshold is None:
            return None
        with self._load_lock:
            if self._mood is not None and self._mood.threshold == threshold:
                return self._mood
            path = mood_index_file(self._cache_dir, threshold)
            if not path.exists():
                return None
            try:
                self._mood = load_mood_index(path)
            except OutdatedCacheError as outdated:
                logger.info("[sections] %s", outdated)
                return None
            except (OSError, ValueError, KeyError, pickle.UnpicklingError):  # a damaged file reads as a bad pickle
                logger.warning("[sections] Could not read %s; rebuild it", path, exc_info=True)
                return None
            return self._mood

    def get_mood_subspace(self) -> MoodSubspaceIndex | None:
        """The mood subspace index (mood mixes), memory-mapped from its cached file; ``None`` until built."""
        with self._load_lock:
            if self._subspace is not None:
                return self._subspace
            path = mood_subspace_file(self._cache_dir)
            if not path.exists():
                return None
            try:
                self._subspace = load_mood_subspace_index(path)
            except OutdatedCacheError as outdated:
                logger.info("[sections] %s", outdated)
                return None
            except (OSError, ValueError, KeyError, pickle.UnpicklingError):  # a damaged file reads as a bad pickle
                logger.warning("[sections] Could not read %s; rebuild it", path, exc_info=True)
                return None
            return self._subspace

    def mood_subspace_ready(self) -> bool:
        """Whether the mood subspace index is built (loaded or cached on disk)."""
        return self._subspace is not None or mood_subspace_file(self._cache_dir).exists()

    def mood_status(self) -> dict[str, Any]:
        """Whether the mood index is ready at musicnn's current threshold, and its size."""
        threshold = SECTION_THRESHOLDS.get(MOOD_BACKBONE)
        mood = self._mood if self._mood is not None and self._mood.threshold == threshold else None
        ready = mood is not None or (threshold is not None and mood_index_file(self._cache_dir, threshold).exists())
        return {
            "ready": ready,
            "threshold": threshold,
            "songs": len(mood.keys) if mood else None,
            "built_at_ms": mood.built_at_ms if mood else None,
        }

    def status(self) -> dict[str, Any]:
        """Per backbone: threshold in use and whether its index is ready; plus the build's progress."""
        thresholds = SECTION_THRESHOLDS
        backbones = []
        for backbone, threshold in sorted(thresholds.items()):
            loaded = self._loaded.get(backbone)
            ready = (loaded is not None and loaded.info.threshold == threshold) or index_file(
                self._cache_dir, backbone, threshold
            ).exists()
            info = loaded.info if loaded is not None and loaded.info.threshold == threshold else None
            backbones.append(
                {
                    "backbone": backbone,
                    "threshold": threshold,
                    "ready": ready,
                    "songs": info.songs if info else None,
                    "sections": info.sections if info else None,
                    "built_at_ms": info.built_at_ms if info else None,
                }
            )
        with self._build.lock:
            build = {
                "running": self._build.running,
                "backbone": self._build.backbone,
                "done": self._build.done,
                "total": self._build.total,
                "error": self._build.error,
            }
        return {"backbones": backbones, "build": build}

    def start_build(self, *, moods_only: bool = False) -> bool:
        """Rebuild every backbone's index (and the mood index) at its current threshold.

        ``moods_only`` builds just the mood index. False if a build is already running.
        """
        with self._build.lock:
            if self._build.running:
                return False
            self._build.running = True
            self._build.error = None
            self._build.done = self._build.total = 0
        self._stop.clear()
        try:
            self._bts.start_task(
                ManagedTask(
                    task_id=BUILD_TASK_ID,
                    fn=lambda: self._run_build(moods_only=moods_only),
                    stop_event=self._stop,
                    daemon=True,
                )
            )
        except ValueError:
            with self._build.lock:
                self._build.running = False
            return False
        return True

    def _build_mood(self, threshold: float) -> None:
        if self._models_dir is None:
            return
        with self._build.lock:
            self._build.backbone = f"{MOOD_BACKBONE} moods"
            self._build.done = self._build.total = 0

        def progress(done: int, total: int) -> None:
            with self._build.lock:
                self._build.done, self._build.total = done, total

        mood, raw = build_mood_index(
            self._db, self._models_dir, threshold, progress=progress, should_stop=self._stop.is_set
        )
        path = mood_index_file(self._cache_dir, threshold)
        save_mood_index(path, mood, raw)
        with self._load_lock:
            self._mood = None
        self.get_mood()
        logger.info("[sections] Built mood index: %d songs -> %s", len(mood.keys), path)
        self._build_mood_subspace()

    def _build_mood_subspace(self) -> None:
        """The mood mix index: each song's medoid contribution vector per mood (no section threshold)."""
        if self._models_dir is None:
            return
        with self._build.lock:
            self._build.backbone = f"{MOOD_BACKBONE} mood mixes"
            self._build.done = self._build.total = 0

        def progress(done: int, total: int) -> None:
            with self._build.lock:
                self._build.done, self._build.total = done, total

        keys, medoids = build_mood_subspace_index(
            self._db, self._models_dir, progress=progress, should_stop=self._stop.is_set
        )
        path = mood_subspace_file(self._cache_dir)
        save_mood_subspace_index(path, keys, medoids)
        with self._load_lock:
            self._subspace = None
        self.get_mood_subspace()
        logger.info("[sections] Built mood subspace index: %d songs -> %s", len(keys), path)

    def stop(self) -> None:
        """Ask a running build to stop (it checks between songs)."""
        self._stop.set()

    def stop_and_wait(self, timeout: float) -> bool:
        """Stop a running build and wait for it; False if it is still running after *timeout* seconds."""
        return self._bts.cancel_and_join(BUILD_TASK_ID, timeout)

    def discard(self) -> None:
        """Forget every built index, in memory and on disk, because the songs it describes are gone."""
        with self._load_lock:
            self._loaded.clear()
            self._mood = None
            self._subspace = None
            for pattern in _CACHE_FILE_PATTERNS:
                for path in self._cache_dir.glob(pattern):
                    path.unlink(missing_ok=True)
        logger.info("[sections] Section and mood indexes discarded")

    def _run_build(self, *, moods_only: bool = False) -> None:
        # Never raise: the task runner treats a task exception as fatal for the app.
        try:
            for backbone, threshold in sorted(SECTION_THRESHOLDS.items()):
                if moods_only:
                    if backbone == MOOD_BACKBONE:
                        self._build_mood(threshold)
                    continue
                with self._build.lock:
                    self._build.backbone = backbone
                    self._build.done = self._build.total = 0

                def progress(done: int, total: int) -> None:
                    with self._build.lock:
                        self._build.done, self._build.total = done, total

                keys, index = build_section_index(
                    self._db, backbone, threshold, progress=progress, should_stop=self._stop.is_set
                )
                path = index_file(self._cache_dir, backbone, threshold)
                save_section_index(path, backbone, threshold, keys, index)
                with self._load_lock:
                    self._loaded.pop(backbone, None)
                self.get(backbone)  # load it now: the comparison needs it next
                logger.info("[sections] Built %s index at %.2f: %d songs -> %s", backbone, threshold, len(keys), path)
                if backbone == MOOD_BACKBONE:
                    self._build_mood(threshold)
        except InterruptedError:
            logger.info("[sections] Index build stopped")
        except Exception as error:
            logger.exception("[sections] Index build failed")
            with self._build.lock:
                self._build.error = str(error)
        finally:
            with self._build.lock:
                self._build.running = False
                self._build.backbone = None
