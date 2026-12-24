"""The library map's layout: built in the background, stored in the database, kept current by Nomarr itself.

The layout is a cache of the cold vectors of one backbone laid out on a plane and in space (see
``components/ml/vectors/ml_library_map_comp``). Four things keep it in step with the library, none of
which needs anyone to press a button (a button exists too, in the power tools):

* no layout and vectors to build one from: one background build starts;
* a layout drawn by an algorithm this version does not have: nothing can be placed on it, so it is rebuilt;
* songs that gained a vector since: the layout's algorithm places them (UMAP: beside the song they sound most
  like), in the background, and no point that is already on the map moves;
* enough of the library has changed (songs placed plus songs removed since the build reach
  ``LIBRARY_MAP_REBUILD_FRACTION`` of the songs it was fitted on): one background rebuild starts.

A build and a placement share one task slot, so they never overlap. A failed build is retried by the policy
in ``constants/retry_policy.py``, never in a tight loop. While a rebuild runs the old map keeps answering.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from nomarr.components.ml.vectors.ml_library_map_comp import (
    LAYOUT_ALGORITHMS,
    FittedLayout,
    fit_layout,
    place_vectors,
)
from nomarr.helpers.build_retry_helper import AutoBuildRetry
from nomarr.helpers.constants.library_map import (
    DEFAULT_LAYOUT_ALGORITHM,
    LIBRARY_MAP_REBUILD_FRACTION,
    LIBRARY_MAP_REBUILD_MIN_INTERVAL_S,
    LIBRARY_MAP_SETTLED_SONGS,
    MIN_SONGS_FOR_MAP,
    PLACEMENT_BATCH,
    SNAPSHOT_CHECK_SECONDS,
)
from nomarr.helpers.constants.retry_policy import CACHE_STALE_CHECK_SECONDS
from nomarr.helpers.dataclasses.library_map_dataclass import LayoutRecord, MapSnapshot
from nomarr.helpers.managed_task import ManagedTask
from nomarr.helpers.memory_helper import return_freed_memory
from nomarr.helpers.time_helper import internal_s, now_ms

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from nomarr.helpers.dataclasses.vector_dataclass import ColdVectorSignature
    from nomarr.persistence.db import Database
    from nomarr.services.background_tasks_svc import BackgroundTaskService

logger = logging.getLogger(__name__)

BUILD_TASK_ID = "explore:library-map-build"


@dataclass
class _Build:
    running: bool = False
    backbone: str | None = None
    kind: str = ""  # "build" or "place"
    phase: str = ""
    done: int = 0
    total: int = 0
    error: str | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)


class LibraryMapService:
    """Builds, places into, and serves the library map of the playlist backbone (and others on request)."""

    def __init__(
        self,
        db: Database,
        bts: BackgroundTaskService,
        backbone: Callable[[], str],
        clock: Callable[[], float] = lambda: internal_s().value,
    ) -> None:
        self._db = db
        self._bts = bts
        self._backbone = backbone
        self._clock = clock
        self._build = _Build()
        self._stop = threading.Event()
        self._retry = AutoBuildRetry()
        self._snapshots: dict[str, tuple[float, MapSnapshot]] = {}
        self._snapshot_lock = threading.Lock()
        self._checked: dict[str, float] = {}

    # ── what the map is, and what it needs ──────────────────────

    @property
    def default_backbone(self) -> str:
        """The backbone the similarity features use, and the one Nomarr keeps a map of by itself."""
        return self._backbone()

    def start_maintenance(self) -> None:
        """At startup, check the map in the background and start a build or placement if one is due."""

        def check() -> None:
            try:
                self.ensure_fresh()
            except Exception:  # a background convenience: never take the app down
                logger.warning("[map] Checking the library map at startup failed", exc_info=True)

        threading.Thread(target=check, name="library-map-startup", daemon=True).start()

    def plan(self, backbone: str, vectors: ColdVectorSignature | None = None) -> str | None:
        """What *backbone*'s map needs now: ``"build"``, ``"place"`` or ``None`` (nothing).

        With nothing to build from (fewer than ``MIN_SONGS_FOR_MAP`` vectors) nothing is needed.
        """
        signature = vectors or self._db.ml.cold_vector_signature(backbone)
        if signature.count < MIN_SONGS_FOR_MAP:
            return None
        layout = self._db.ml.library_map.get_layout(backbone)
        if layout is None or layout.algorithm not in LAYOUT_ALGORITHMS:
            return "build"
        counts = self._db.ml.library_map.counts(backbone)
        if counts.without_point == 0 and counts.points == 0:
            return "build"
        if self.changed_since_build(layout, counts.points, counts.without_point) >= self.rebuild_at(
            layout
        ) and self.may_rebuild(layout, now_ms().value):
            return "build"
        return "place" if counts.without_point > 0 else None

    @staticmethod
    def changed_since_build(layout: LayoutRecord, points: int, without_point: int) -> int:
        """Songs placed or removed since the build, counting those still waiting for a point as placed."""
        removed = max(layout.built_count + layout.placed_count - points, 0)
        return layout.placed_count + without_point + removed

    @staticmethod
    def may_rebuild(layout: LayoutRecord, now: int) -> bool:
        """Whether enough time has passed since the build for a rebuild (always, while the layout is small)."""
        if layout.built_count < LIBRARY_MAP_SETTLED_SONGS:
            return True
        return now - layout.built_at_ms >= LIBRARY_MAP_REBUILD_MIN_INTERVAL_S * 1000

    @staticmethod
    def rebuild_at(layout: LayoutRecord) -> float:
        """How many changed songs make the layout worth rebuilding."""
        return max(1.0, LIBRARY_MAP_REBUILD_FRACTION * layout.built_count)

    def ensure_fresh(self, backbone: str | None = None) -> None:
        """Start the build or placement the map needs, if any and none is running or waiting out a failure.

        Asked at startup and on every map request; the database is asked at most every
        ``CACHE_STALE_CHECK_SECONDS`` per backbone.
        """
        backbone = backbone or self.default_backbone
        now = self._clock()
        with self._snapshot_lock:
            last = self._checked.get(backbone)
            if last is not None and now - last < CACHE_STALE_CHECK_SECONDS:
                return
            self._checked[backbone] = now
        with self._build.lock:
            if self._build.running:
                return
        action = self.plan(backbone)
        if action is None or not self._retry.allowed():
            return
        if action == "build":
            self.start_build(backbone, automatic=True)
        else:
            self.start_placement(backbone)

    # ── serving ─────────────────────────────────────────────────

    def snapshot(self, backbone: str | None = None) -> MapSnapshot | None:
        """The stored points of *backbone* in a fixed order, or ``None`` if it has no layout yet.

        Held in memory; the database is asked whether the layout changed at most every ``SNAPSHOT_CHECK_SECONDS``.
        """
        backbone = backbone or self.default_backbone
        now = self._clock()
        with self._snapshot_lock:
            held = self._snapshots.get(backbone)
            if held is not None and now - held[0] < SNAPSHOT_CHECK_SECONDS:
                return held[1]
            stamp = self._db.ml.library_map.stamp(backbone)
            if stamp is None:
                self._snapshots.pop(backbone, None)
                return None
            if held is not None and (held[1].revision, len(held[1].songs)) == stamp:
                self._snapshots[backbone] = (now, held[1])
                return held[1]
            points = self._db.ml.library_map.list_points(backbone)
            snapshot = MapSnapshot(revision=points.revision, songs=points.songs, places=points.places)
            self._snapshots[backbone] = (now, snapshot)
            return snapshot

    def status(self, backbone: str | None = None) -> dict[str, Any]:
        """Whether *backbone* has a map, how current it is, and the build's progress."""
        backbone = backbone or self.default_backbone
        layout = self._db.ml.library_map.get_layout(backbone)
        counts = self._db.ml.library_map.counts(backbone) if layout is not None else None
        with self._build.lock:
            build = {
                "running": self._build.running,
                "backbone": self._build.backbone,
                "kind": self._build.kind,
                "phase": self._build.phase,
                "done": self._build.done,
                "total": self._build.total,
                "error": self._build.error,
            }
        build["gave_up"] = self._retry.exhausted
        changed = rebuild_at = None
        if layout is not None and counts is not None:
            changed = self.changed_since_build(layout, counts.points, counts.without_point)
            rebuild_at = self.rebuild_at(layout)
        return {
            "backbone": backbone,
            "ready": layout is not None and counts is not None and counts.points > 0,
            "algorithm": layout.algorithm if layout else None,
            "params": layout.params if layout else {},
            "songs": counts.points if counts else None,
            "waiting": counts.without_point if counts else None,
            "built_count": layout.built_count if layout else None,
            "placed": layout.placed_count if layout else None,
            "changed": changed,
            "rebuild_at": rebuild_at,
            "built_at_ms": layout.built_at_ms if layout else None,
            "build": build,
        }

    # ── building ────────────────────────────────────────────────

    def start_build(
        self,
        backbone: str | None = None,
        *,
        algorithm: str = DEFAULT_LAYOUT_ALGORITHM,
        params: Mapping[str, float] | None = None,
        automatic: bool = False,
    ) -> bool:
        """Build *backbone*'s map in the background; False if a build or placement is already running.

        A build someone asked for (not ``automatic``) starts the retry count again.
        """
        backbone = backbone or self.default_backbone
        if not self._claim(backbone, "build"):
            return False
        if not automatic:
            self._retry.reset()
        return self._start(lambda: self._run_build(backbone, algorithm, dict(params or {})))

    def start_placement(self, backbone: str | None = None) -> bool:
        """Place songs that have no point yet, in the background; False if a task is already running."""
        backbone = backbone or self.default_backbone
        if not self._claim(backbone, "place"):
            return False
        return self._start(lambda: self._run_placement(backbone))

    def _claim(self, backbone: str, kind: str) -> bool:
        with self._build.lock:
            if self._build.running:
                return False
            self._build.running = True
            self._build.backbone = backbone
            self._build.kind = kind
            self._build.phase = "reading"
            self._build.error = None
            self._build.done = self._build.total = 0
        return True

    def _start(self, fn: Callable[[], None]) -> bool:
        self._stop.clear()
        try:
            self._bts.start_task(ManagedTask(task_id=BUILD_TASK_ID, fn=fn, stop_event=self._stop, daemon=True))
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
        """Forget every layout, in memory and in the database, because the songs they describe are gone."""
        with self._snapshot_lock:
            self._snapshots.clear()
            self._checked.clear()
        self._db.ml.library_map.discard()
        logger.info("[map] Library map discarded")

    def _progress(self, phase: str, done: int, total: int) -> None:
        with self._build.lock:
            self._build.phase, self._build.done, self._build.total = phase, done, total

    def _finish(self, *, error: str | None = None) -> None:
        with self._snapshot_lock:
            self._checked.clear()  # look again soon: a build changes what the map needs
        with self._build.lock:
            self._build.running = False
            self._build.error = error

    def _run_build(self, backbone: str, algorithm: str, params: dict[str, float]) -> None:
        # Never raise: the task runner treats a task exception as fatal for the app.
        error: str | None = None
        try:
            self._progress("reading", 0, 0)
            cold = self._db.ml.list_cold_vectors(backbone)
            started = now_ms().value
            fitted, places = fit_layout(
                algorithm, cold.vectors, params, progress=self._progress, should_stop=self._stop.is_set
            )
            self._progress("writing", 0, 0)
            record = LayoutRecord(
                backbone=backbone,
                algorithm=fitted.algorithm,
                params=fitted.params,
                origin_x=fitted.origin[0],
                origin_y=fitted.origin[1],
                scale=fitted.scale,
                space_origin=fitted.space_origin,
                space_scale=fitted.space_scale,
                built_count=len(cold.songs),
                placed_count=0,
                vector_count=cold.signature.count,
                vector_updated_ms=cold.signature.last_updated_ms,
                built_at_ms=started,
                revision=0,
            )
            self._db.ml.library_map.replace_layout(record, fitted.basis, cold.songs, places)
            self._retry.reset()
            logger.info("[map] Built the %s library map: %d songs (%s)", backbone, len(cold.songs), algorithm)
            del cold, fitted, places
            return_freed_memory()
        except InterruptedError:
            logger.info("[map] Library map build stopped")
        except Exception as failure:
            self._retry.record_failure()
            if self._retry.exhausted:
                logger.exception("[map] Library map build failed; giving up until someone presses Build")
            else:
                logger.exception("[map] Library map build failed; it will be retried")
            error = str(failure)
        finally:
            self._finish(error=error)

    def _run_placement(self, backbone: str) -> None:
        error: str | None = None
        try:
            layout = self._db.ml.library_map.get_layout(backbone)
            basis = self._db.ml.library_map.get_basis(backbone)
            if layout is None or basis is None:
                return
            fitted = FittedLayout(
                layout.algorithm,
                layout.params,
                basis,
                (layout.origin_x, layout.origin_y),
                layout.scale,
                layout.space_origin,
                layout.space_scale,
            )
            counts = self._db.ml.library_map.counts(backbone)
            total = counts.without_point
            done = 0
            self._progress("placing", 0, total)
            while True:
                if self._stop.is_set():
                    raise InterruptedError
                pending = self._db.ml.library_map.pending_vectors(backbone, PLACEMENT_BATCH)
                if not pending.songs:
                    break
                signature = self._db.ml.cold_vector_signature(backbone)
                added = self._db.ml.library_map.add_points(
                    backbone,
                    pending.songs,
                    place_vectors(fitted, pending.vectors),
                    vector_count=signature.count,
                    vector_updated_ms=signature.last_updated_ms,
                )
                done += len(pending.songs)
                self._progress("placing", min(done, total), total)
                if added == 0:  # nothing stuck: a song that vanished between the read and the write
                    break
            self._retry.reset()
            logger.info("[map] Placed %d songs on the %s library map", done, backbone)
        except InterruptedError:
            logger.info("[map] Library map placement stopped")
        except Exception as failure:
            self._retry.record_failure()
            logger.exception("[map] Library map placement failed")
            error = str(failure)
        finally:
            self._finish(error=error)
