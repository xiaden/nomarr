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
import threading
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from nomarr.components.ml.segmentation.ml_section_index_comp import (
    SectionIndexInfo,
    build_section_index,
    index_file,
    load_section_index,
    save_section_index,
)
from nomarr.components.ml.segmentation.ml_section_settings_comp import load_section_thresholds
from nomarr.helpers.managed_task import ManagedTask

if TYPE_CHECKING:
    from pathlib import Path

    from nomarr.components.ml.segmentation.ml_section_similarity_comp import SectionIndex
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.db import Database
    from nomarr.services.background_tasks_svc import BackgroundTaskService

logger = logging.getLogger(__name__)

BUILD_TASK_ID = "research:section-index-build"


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

    def __init__(self, db: Database, bts: BackgroundTaskService, cache_dir: Path) -> None:
        self._db = db
        self._bts = bts
        self._cache_dir = cache_dir
        self._loaded: dict[str, LoadedIndex] = {}
        self._load_lock = threading.Lock()
        self._build = _Build()
        self._stop = threading.Event()

    def preload(self) -> None:
        """Load every cached index in the background, so the first comparison doesn't wait on disk."""

        def load_all() -> None:
            for backbone in load_section_thresholds(self._db):
                try:
                    self.get(backbone)
                except Exception:  # a background convenience: never take the app down
                    logger.warning("[sections] Preloading %s failed", backbone, exc_info=True)

        threading.Thread(target=load_all, name="section-index-preload", daemon=True).start()

    def get(self, backbone: str) -> LoadedIndex | None:
        """The backbone's index at its current threshold, loading the cached file if needed."""
        threshold = load_section_thresholds(self._db).get(backbone)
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
            except (OSError, ValueError, KeyError):
                logger.warning("[sections] Could not read %s; rebuild it", path, exc_info=True)
                return None
            loaded = LoadedIndex(info, keys, index, {key: i for i, key in enumerate(keys)})
            self._loaded[backbone] = loaded
            return loaded

    def status(self) -> dict[str, Any]:
        """Per backbone: threshold in use and whether its index is ready; plus the build's progress."""
        thresholds = load_section_thresholds(self._db)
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

    def start_build(self) -> bool:
        """Rebuild every backbone's index at its current threshold. False if a build is running."""
        with self._build.lock:
            if self._build.running:
                return False
            self._build.running = True
            self._build.error = None
            self._build.done = self._build.total = 0
        self._stop.clear()
        try:
            self._bts.start_task(ManagedTask(task_id=BUILD_TASK_ID, fn=self._run_build, daemon=True))
        except ValueError:
            with self._build.lock:
                self._build.running = False
            return False
        return True

    def stop(self) -> None:
        """Ask a running build to stop (it checks between songs)."""
        self._stop.set()

    def _run_build(self) -> None:
        # Never raise: the task runner treats a task exception as fatal for the app.
        try:
            for backbone, threshold in sorted(load_section_thresholds(self._db).items()):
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
