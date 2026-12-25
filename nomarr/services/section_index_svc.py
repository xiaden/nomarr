"""Library-wide section indexes: built in the background, cached on disk, kept in memory.

One index per backbone, built at that backbone's current section threshold
(Research -> Embeddings). Building reads every processed song's stored embedding
stream (no models run) and takes minutes on a large library, so it runs as a
background task; the result is cached to ``<cache_dir>/sections-<backbone>-<T>.npz``
and loaded into memory on first use. Changing a threshold makes the matching file
the one asked for, so a rebuild is needed before that backbone can be used.

Only the mood subspace index (mood mixes, which the web UI and the Navidrome plugin call) is
required by a feature outside Research, so it alone is self-maintained: when it is missing,
from another format or built from streams that have since changed, one background build
starts at startup and when a mood mix asks for it. The section indexes and the mood index
serve the Research area only and are built from the UI.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from nomarr.components.ml.segmentation.ml_mood_index_comp import (
    BACKBONE as MOOD_BACKBONE,
)
from nomarr.components.ml.segmentation.ml_mood_index_comp import (
    MoodIndex,
    build_mood_index,
    is_current_mood_index,
    load_mood_index,
    mood_index_file,
    save_mood_index,
)
from nomarr.components.ml.segmentation.ml_mood_subspace_comp import (
    MoodSubspaceIndex,
    build_mood_subspace_index,
    is_current_mood_subspace_index,
    load_mood_subspace_index,
    mood_subspace_file,
    save_mood_subspace_index,
)
from nomarr.components.ml.segmentation.ml_section_index_comp import (
    SectionIndexInfo,
    build_section_index,
    index_file,
    is_current_section_index,
    load_section_index,
    save_section_index,
)
from nomarr.helpers.build_retry_helper import AutoBuildRetry
from nomarr.helpers.constants.retry_policy import CACHE_STALE_CHECK_SECONDS
from nomarr.helpers.constants.section_thresholds import SECTION_THRESHOLDS
from nomarr.helpers.constants.user_errors import INDEX_BUILD_FAILED
from nomarr.helpers.exceptions import DAMAGED_CACHE_ERRORS, OutdatedCacheError
from nomarr.helpers.managed_task import ManagedTask
from nomarr.helpers.time_helper import internal_s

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
# Requests ask whether the mood mix index is stale at most every CACHE_STALE_CHECK_SECONDS:
# the check is one count over the musicnn streams, but mood mixes are asked for in bursts.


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
    subspace: bool = False  # the running build includes the mood subspace index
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
        self._subspace_retry = AutoBuildRetry()
        self._subspace_checked: tuple[float, bool] | None = None  # (monotonic time, stale)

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
            try:
                self.ensure_mood_subspace()
            except Exception:  # a background convenience: never take the app down
                logger.warning("[sections] Checking the mood mix index at startup failed", exc_info=True)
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
            except DAMAGED_CACHE_ERRORS:  # a damaged file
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
            except DAMAGED_CACHE_ERRORS:  # a damaged file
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
            except DAMAGED_CACHE_ERRORS:  # a damaged file
                logger.warning("[sections] Could not read %s; rebuild it", path, exc_info=True)
                return None
            return self._subspace

    def ensure_mood_subspace(self) -> MoodSubspaceIndex | None:
        """The mood mix index to answer with now, starting a background build when it is missing or out of date.

        A missing, other-format or damaged index answers ``None`` while the build runs. An index
        whose streams have changed since it was built keeps answering until the new one is ready.
        """
        index = self.get_mood_subspace()
        if index is None:
            if self._streams_exist():
                self._start_subspace_build("missing or from another format")
        elif self.mood_subspace_stale(index):
            self._start_subspace_build("built from streams that have changed")
        return index

    def mood_subspace_stale(self, index: MoodSubspaceIndex) -> bool:
        """True when the musicnn streams changed since *index* was built (their count or newest write time).

        Asked of the database at most every ``CACHE_STALE_CHECK_SECONDS``. An index that records no
        signature (written before it was kept) is stale.
        """
        now = internal_s().value
        checked = self._subspace_checked
        if checked is not None and now - checked[0] < CACHE_STALE_CHECK_SECONDS:
            return checked[1]
        try:
            stale = index.signature is None or index.signature != self._db.ml.embedding_stream_signature(MOOD_BACKBONE)
        except Exception:  # a failed check must not fail the request that asked
            logger.warning("[sections] Could not check whether the mood mix index is stale", exc_info=True)
            return False
        self._subspace_checked = (now, stale)
        return stale

    def _streams_exist(self) -> bool:
        """Whether there is anything to build the mood mix index from."""
        try:
            return self._db.ml.embedding_stream_signature(MOOD_BACKBONE)[0] > 0
        except Exception:  # a failed check must not fail the request that asked
            logger.warning("[sections] Could not count the musicnn streams", exc_info=True)
            return False

    def _start_subspace_build(self, why: str) -> None:
        """Start the mood mix index build unless one is running or the retry policy says to wait."""
        if self._subspace_retry.exhausted:
            return  # gave up loudly after the last failure; Build in the UI starts the count again
        if not self._subspace_retry.allowed():
            return
        if self.start_build(subspace_only=True, automatic=True):
            logger.info("[sections] Mood mix index %s: building it in the background", why)

    def mood_subspace_status(self) -> dict[str, Any]:
        """State of the mood mix index for the UI: ready, stale, size, and the build's progress or failure."""
        index = self.get_mood_subspace()
        with self._build.lock:
            building = self._build.running and self._build.subspace
            done, total, error = self._build.done, self._build.total, self._build.error
        return {
            "ready": index is not None,
            "stale": index is not None and self.mood_subspace_stale(index),
            "songs": len(index.keys) if index is not None else None,
            "built_at_ms": index.built_at_ms if index is not None else None,
            "building": building,
            "done": done if building else 0,
            "total": total if building else 0,
            "error": error,
            "gave_up": self._subspace_retry.exhausted,
        }

    def mood_subspace_ready(self) -> bool:
        """Whether the mood subspace index is built (loaded or cached on disk)."""
        return self._subspace is not None or is_current_mood_subspace_index(mood_subspace_file(self._cache_dir))

    def mood_status(self) -> dict[str, Any]:
        """Whether the mood index is ready at musicnn's current threshold, and its size."""
        threshold = SECTION_THRESHOLDS.get(MOOD_BACKBONE)
        mood = self._mood if self._mood is not None and self._mood.threshold == threshold else None
        ready = mood is not None or (
            threshold is not None and is_current_mood_index(mood_index_file(self._cache_dir, threshold))
        )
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
            ready = (loaded is not None and loaded.info.threshold == threshold) or is_current_section_index(
                index_file(self._cache_dir, backbone, threshold)
            )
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

    def start_build(self, *, moods_only: bool = False, subspace_only: bool = False, automatic: bool = False) -> bool:
        """Rebuild every backbone's index (and the mood index) at its current threshold.

        ``moods_only`` builds the mood index and the mood mix index; ``subspace_only`` just the
        mood mix index (what self-maintenance starts). A build someone asked for starts the
        retry count again. False if a build is already running.
        """
        with self._build.lock:
            if self._build.running:
                return False
            self._build.running = True
            self._build.subspace = True  # every build ends with the mood mix index, or is only that
            self._build.error = None
            self._build.done = self._build.total = 0
        if not automatic:
            self._subspace_retry.reset()
        self._stop.clear()
        try:
            self._bts.start_task(
                ManagedTask(
                    task_id=BUILD_TASK_ID,
                    fn=lambda: self._run_build(moods_only=moods_only, subspace_only=subspace_only),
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

        # Read before the build, so streams written while it runs make the result stale, not current.
        signature = self._db.ml.embedding_stream_signature(MOOD_BACKBONE)
        keys, medoids = build_mood_subspace_index(
            self._db, self._models_dir, progress=progress, should_stop=self._stop.is_set
        )
        path = mood_subspace_file(self._cache_dir)
        save_mood_subspace_index(path, keys, medoids, signature)
        with self._load_lock:
            self._subspace = None
            self._subspace_checked = None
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
            self._subspace_checked = None
            for pattern in _CACHE_FILE_PATTERNS:
                for path in self._cache_dir.glob(pattern):
                    path.unlink(missing_ok=True)
        logger.info("[sections] Section and mood indexes discarded")

    def _run_build(self, *, moods_only: bool = False, subspace_only: bool = False) -> None:
        # Never raise: the task runner treats a task exception as fatal for the app.
        try:
            if subspace_only:
                self._build_mood_subspace()
                self._subspace_retry.reset()
                return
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
            self._subspace_retry.reset()
        except InterruptedError:
            logger.info("[sections] Index build stopped")
        except Exception:
            with self._build.lock:
                in_subspace = subspace_only or (self._build.backbone or "").endswith("mood mixes")
            if in_subspace:
                self._subspace_retry.record_failure()
            if in_subspace and self._subspace_retry.exhausted:
                logger.exception(
                    "[sections] Index build failed; giving up until someone presses Build or the app restarts"
                )
            else:
                logger.exception("[sections] Index build failed; it will be retried")
            with self._build.lock:
                self._build.error = INDEX_BUILD_FAILED
        finally:
            with self._build.lock:
                self._build.running = False
                self._build.subspace = False
                self._build.backbone = None
