"""Library pipeline: the single owner of library background jobs.

Owns every background job that moves a library through its pipeline: scans,
tag writes, format conversion, calibration generation and calibration apply. It starts and stops
them, keeps their in-memory progress, reports their status, and advances the
four pipeline axes when they finish:

- scan_state: not_scanned / scanning / scanned
- ml_state: not_ML_processed / ML_processing / ML_processed
- calibration_state: not_calibrated / calibrating / calibrated
- tag_write_state: not_written / writing / written

Facades call this service; it never calls facades. Anything it needs from a
facade (the Navidrome rescan) is injected by the composition root.
"""

from __future__ import annotations

import functools
import logging
import threading
import time
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, TypeVar

from nomarr.components.analytics.mood_analysis_comp import get_mood_value_counts
from nomarr.components.library import bulk_set_not_hydrated, list_all_libraries
from nomarr.components.library.library_records_comp import get_library_record
from nomarr.components.library.library_scan_state_comp import (
    bulk_transition_pipeline_axis,
    get_libraries_in_axis_state,
    get_pipeline_state,
    get_scan_state,
)
from nomarr.components.library.library_song_state_comp import (
    count_uncalibrated_tagged_songs,
    count_untagged_files,
    get_uncalibrated_tagged_song_paths,
)
from nomarr.components.library.reconciliation_comp import count_files_needing_reconciliation
from nomarr.components.library.scan_lifecycle_comp import (
    is_scan_stale,
    on_scan_complete_pipeline_hook,
    transition_pipeline_axis,
    update_scan_progress,
)
from nomarr.components.library.work_dir_comp import clear_work_dir
from nomarr.components.ml.calibration.ml_calibration_state_comp import (
    compute_reconciliation_info,
    count_recent_calibration_states,
    get_latest_calibration_state_updated_at,
)
from nomarr.components.ml.onnx.ml_discovery_comp import discover_heads_no_db
from nomarr.helpers import ManagedTask
from nomarr.helpers.constants.concurrency_limits import CALIBRATION_RERUN_WAIT_S
from nomarr.helpers.constants.pipeline_states import (
    CAL_COMPLETE,
    CAL_IN_PROGRESS,
    CAL_NOT_CALIBRATED,
    CAL_STATE_FIELD,
    ML_COMPLETE,
    ML_IN_PROGRESS,
    ML_STATE_FIELD,
    SCAN_IN_PROGRESS,
    SCAN_NOT_SCANNED,
    SCAN_STATE_FIELD,
    WRITE_COMPLETE,
    WRITE_IN_PROGRESS,
    WRITE_NOT_WRITTEN,
    WRITE_STATE_FIELD,
)
from nomarr.helpers.dto.library_dto import LibraryPipelineStatusDTO, StartScanResult, WriteTagsResult
from nomarr.helpers.exceptions import LibraryOperationConflict, TaskCancelledError
from nomarr.helpers.task_ids import (
    CALIBRATION_APPLY_TASK_ID,
    CALIBRATION_GENERATE_TASK_ID,
    library_task_id,
    write_tags_task_id,
)
from nomarr.helpers.time_helper import internal_ms, now_ms
from nomarr.workflows.calibration.apply_calibration_wf import apply_calibration_wf
from nomarr.workflows.calibration.generate_calibration_wf import generate_histogram_calibration_wf
from nomarr.workflows.library.clean_container_tags_wf import clean_container_tags_workflow
from nomarr.workflows.library.convert_library_format_wf import convert_library_format_workflow
from nomarr.workflows.library.scan_library_full_wf import scan_library_full_workflow
from nomarr.workflows.library.scan_library_quick_wf import scan_library_quick_workflow
from nomarr.workflows.library.scan_setup_wf import scan_setup_workflow
from nomarr.workflows.processing.reconcile_library_tags_wf import reconcile_library_tags_workflow

if TYPE_CHECKING:
    from collections.abc import Callable

    from nomarr.components.conversion.format_policy_comp import FormatPolicy
    from nomarr.helpers.dataclasses.library_dataclass import Library
    from nomarr.helpers.dto.format_conversion_dto import ConversionResult, TagCleanResult
    from nomarr.helpers.dto.recalibration_dto import ApplyCalibrationResult
    from nomarr.persistence.db import Database
    from nomarr.services.background_tasks_svc import BackgroundTaskService

logger = logging.getLogger(__name__)

RequestedMode = Literal["none", "files", "database"]
_CONVERT_OPERATION = "format_convert"  # the slot both Curate → Formats jobs (convert, clean tags) share
_R = TypeVar("_R")


@dataclass
class PipelineConfig:
    """Static settings the pipeline jobs need."""

    models_dir: str
    namespace: str
    version_tag_key: str
    tagger_version: str


class _NothingToApplyError(RuntimeError):
    """A calibration run ended without values that may be applied; the message is written for a person."""


class _JobProgress:
    """Thread-safe progress/result holder for one singleton background job."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.progress: dict[str, Any] = {}
        self.result: Any = None
        self.error: Exception | None = None

    def reset(self) -> None:
        with self._lock:
            self.progress = {}
        self.result = None
        self.error = None

    def update(self, **kwargs: Any) -> None:
        with self._lock:
            self.progress.update(kwargs)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return dict(self.progress)

    @property
    def reason(self) -> str | None:
        """Why the job failed, in words a page may show; the text of an unexpected error stays in the log."""
        if self.error is None:
            return None
        if isinstance(self.error, _NothingToApplyError):
            return str(self.error)
        return "an unexpected error stopped it; the log says why"


class LibraryPipelineService:
    """Start, stop, track and complete library background jobs."""

    def __init__(
        self,
        db: Database,
        bts: BackgroundTaskService,
        cfg: PipelineConfig,
        on_tags_written: Callable[[], object] | None = None,
    ) -> None:
        """Wire the pipeline.

        Args:
            db: Database facade.
            bts: Background task runner the jobs run on.
            cfg: Static job settings.
            on_tags_written: Called after a library fully drains its tag
                writes; the app wires the Navidrome rescan here.

        """
        self.db = db
        self.bts = bts
        self.cfg = cfg
        self._on_tags_written = on_tags_written
        self._generation = _JobProgress()
        self._apply = _JobProgress()
        self._conversions: dict[str, _JobProgress] = {}  # by library_uuid
        # Makes "no scan job yet, axis scanning" mean an orphan, not a scan being started a moment ago.
        self._scan_start_lock = threading.Lock()

    # ------------------------------------------------------------------
    # Scans
    # ------------------------------------------------------------------

    def start_scan(
        self,
        library: Library,
        *,
        full: bool = False,
    ) -> StartScanResult:
        """Admit and start a scan job for a library.

        Raises:
            LibraryOperationConflict: The library is already scanning or writing.

        """
        with self._scan_start_lock:
            self._close_orphaned_scan(library)
            scan_setup_workflow(self.db, library, scan_type="full" if full else "quick")
            return self._dispatch_scan(library, full=full, repair=False)

    def _close_orphaned_scan(self, library: Library) -> None:
        """Release a library whose scan is recorded as running but has no running job.

        A scan record left ``in_progress`` (by a crash or a restart) would block every new
        scan through the one-scan-in-progress constraint, and a ``scanning`` axis with no
        job would refuse the next admission, so both are closed here.
        """
        if self._is_task_running(library_task_id(library, "scan")):
            return
        if get_pipeline_state(self.db, library).scan_state == SCAN_IN_PROGRESS:
            transition_pipeline_axis(self.db, library, SCAN_STATE_FIELD, SCAN_NOT_SCANNED)
        current = self.db.library.get_scan(library)
        if current is not None and current.status == "in_progress":
            update_scan_progress(self.db, library, status="error", scan_error="Scan interrupted")

    def repair_tags(self, library: Library) -> StartScanResult:
        """Mark every song in a library for tag re-extraction and start a full scan.

        Scan admission is taken before any song state changes, so a conflicting
        scan leaves the library untouched.
        """
        with self._scan_start_lock:
            self._close_orphaned_scan(library)
            scan_setup_workflow(self.db, library, scan_type="full")
            try:
                files_queued = bulk_set_not_hydrated(self.db, library)
            except Exception:
                self._release_scan_admission(library)
                raise
            logger.info("Marked %d files for tag re-hydration in library %s", files_queued, library.name)
            result = self._dispatch_scan(library, full=True, repair=True)
        result.files_queued = files_queued
        return result

    def cancel_scan(self, library: Library) -> bool:
        """Signal a library's running scan to stop. Returns whether one was running."""
        return bool(self.bts.cancel_task(library_task_id(library, "scan")))

    def _dispatch_scan(self, library: Library, *, full: bool, repair: bool) -> StartScanResult:
        """Start an admitted scan; release the admission if the job cannot start (#168)."""
        task_id = library_task_id(library, "scan")
        stop_event = threading.Event()
        if full:
            fn = functools.partial(
                scan_library_full_workflow,
                db=self.db,
                library=library,
                stop_event=stop_event,
            )
        else:
            fn = functools.partial(
                scan_library_quick_workflow,
                db=self.db,
                library=library,
                stop_event=stop_event,
            )
        # Repair scans re-extract tags only; they must not restart the ML pass.
        on_complete = None if repair else (lambda _r: on_scan_complete_pipeline_hook(self.db, library))
        try:
            self.bts.start_task(
                ManagedTask(task_id=task_id, fn=fn, stop_event=stop_event, on_complete=on_complete, daemon=True)
            )
        except Exception:
            self._release_scan_admission(library)
            raise
        return StartScanResult(files_discovered=0, files_queued=0, files_skipped=0, files_removed=0, job_ids=[task_id])

    def _release_scan_admission(self, library: Library) -> None:
        try:
            transition_pipeline_axis(self.db, library, SCAN_STATE_FIELD, SCAN_NOT_SCANNED)
            update_scan_progress(self.db, library, status="error", scan_error="Scan could not be started")
        except Exception:
            logger.exception("Failed to release scan admission for library %s", library.name)

    def quiesce_library(self, library: Library, timeout: float) -> None:
        """Stop a library's scan and tag-write jobs and wait for them (and their callbacks).

        Raises:
            RuntimeError: A job is still running after ``timeout`` seconds.

        """
        if not self.bts.cancel_and_join(library_task_id(library, "scan"), timeout):
            msg = f"Library {library.name!r}: scan task is still running"
            raise RuntimeError(msg)
        if not self.bts.cancel_and_join(write_tags_task_id(library), timeout):
            msg = f"Library {library.name!r}: tag-write task is still running"
            raise RuntimeError(msg)
        if not self.bts.cancel_and_join(library_task_id(library, _CONVERT_OPERATION), timeout):
            msg = f"Library {library.name!r}: format conversion is still running"
            raise RuntimeError(msg)

    def stop_all_jobs(self, timeout: float) -> None:
        """Stop every pipeline job (each library's scan, tag write and format job, and both calibration jobs).

        Raises:
            RuntimeError: A job is still running after ``timeout`` seconds.

        """
        for library in list_all_libraries(self.db):
            self.quiesce_library(library, timeout)
        for task_id, name in (
            (CALIBRATION_GENERATE_TASK_ID, "calibration generation"),
            (CALIBRATION_APPLY_TASK_ID, "calibration apply"),
        ):
            if not self.bts.cancel_and_join(task_id, timeout):
                msg = f"{name} is still running"
                raise RuntimeError(msg)

    def forget_job_results(self) -> None:
        """Drop remembered job progress and results, which describe data that no longer exists."""
        self._conversions.clear()
        self._generation.reset()
        self._apply.reset()

    # ------------------------------------------------------------------
    # Tag writes
    # ------------------------------------------------------------------

    def start_write(self, library: Library, requested_mode: RequestedMode = "none") -> str:
        """Admit and start the tag-write job for a library.

        Every tag write goes through here, so the ``tag_write`` axis always
        reflects the running job and completion always advances it (#178).

        Raises:
            LibraryOperationConflict: Admission refused (scanning, mode change, ...).
            ValueError: A write job is already running for this library.

        """
        self.db.library.regions.admit_tag_write(library)
        stop_event = threading.Event()

        def on_complete(result: WriteTagsResult) -> None:
            try:
                self.on_write_complete(library, result=result)
            except LibraryOperationConflict:
                logger.info("Write completion deferred for %s due to lifecycle conflict", library.name)
            except Exception:
                transition_pipeline_axis(self.db, library, WRITE_STATE_FIELD, WRITE_NOT_WRITTEN)
                raise

        def run() -> WriteTagsResult:
            # The task runner skips on_complete when the job raises or is cancelled, so the
            # admission taken above is given back here or the library stays refused until restart.
            try:
                return reconcile_library_tags_workflow(self.db, library, stop_event, requested_mode)
            except Exception:
                try:
                    transition_pipeline_axis(self.db, library, WRITE_STATE_FIELD, WRITE_NOT_WRITTEN)
                except Exception:
                    logger.exception("Failed to release tag-write admission for library %s", library.name)
                raise

        try:
            return self.bts.start_task(
                ManagedTask(
                    task_id=write_tags_task_id(library),
                    fn=run,
                    stop_event=stop_event,
                    on_complete=on_complete,
                    requested_mode=requested_mode,
                    daemon=True,
                )
            )
        except ValueError:
            raise
        except Exception:
            transition_pipeline_axis(self.db, library, WRITE_STATE_FIELD, WRITE_NOT_WRITTEN)
            raise

    def _dispatch_write(self, library: Library) -> None:
        """Start an automatic tag write, tolerating benign refusals."""
        if get_library_record(self.db, library) is None:
            logger.info("Library %s no longer exists; skipping write dispatch", library.name)
            return
        try:
            task_id = self.start_write(library)
        except LibraryOperationConflict:
            logger.info("Library %s write admission conflicted; leaving work resumable", library.name)
            return
        except ValueError:
            logger.warning("Write-tags task already running for library %s", library.name)
            return
        logger.info("Started write-tags task %s for library %s", task_id, library.name)

    def is_write_running(self, library: Library) -> bool:
        """Whether the library's tag-write job is running."""
        return self._is_task_running(write_tags_task_id(library))

    def handle_auto_write_enabled(self, library: Library) -> None:
        """React to auto-write being enabled for a library."""
        self._dispatch_write(library)

    def handle_auto_write_disabled(self, library: Library) -> None:
        """React to auto-write being disabled for a library."""
        self.stop_write(library)

    def stop_write(self, library: Library, timeout: float | None = None) -> None:
        """Gracefully stop an in-flight write task and wait for it to finish.

        Cooperatively signals the write-tags task to stop and joins its thread
        so callers can guarantee no tag-write work is still mutating source files
        when this returns. If the task stopped with pending work (``cancelled``)
        or failed (``error``), the library's ``tag_write`` axis is reset to
        ``not_written`` so the work remains resumable.

        Args:
            library: Library whose write task to stop.
            timeout: Maximum seconds to wait for the task to finish before giving
                up. ``None`` waits indefinitely.
        """
        task_id = write_tags_task_id(library)
        finished = self.bts.cancel_and_join(task_id, timeout)
        if finished:
            task_status = self.bts.get_task_status(task_id)
            if task_status is not None and task_status.get("status") in {"cancelled", "error"}:
                transition_pipeline_axis(self.db, library, WRITE_STATE_FIELD, WRITE_NOT_WRITTEN)
                logger.info(
                    "Library %s tag_write axis reset to not_written after %s", library.name, task_status["status"]
                )
        logger.info("Stopped write-tags task %s: finished=%s", task_id, finished)

    def on_write_complete(
        self, library: Library, *, result: WriteTagsResult | None = None, remaining: int | None = None
    ) -> None:
        """Complete a drained write run, or leave the axis resumable on partial.

        A full drain (``remaining == 0``, or ``None`` for direct callers that
        already hold an authoritative completion guarantee) advances the
        ``tag_write`` axis to ``written`` and triggers the Navidrome rescan.
        A partial run (``remaining > 0``) is not a failure: the axis returns to
        ``not_written`` so the remaining work stays resumable, and the Navidrome
        rescan is deliberately skipped until the library fully drains.

        Args:
            library: Library whose tag writes completed.
            remaining: Reconciliation count observed by the managed task's
                completion callback. ``None`` is retained for direct callers
                that already have an authoritative completion guarantee.

        """
        if result is not None:
            remaining = result.remaining
            if result.outcome != "complete" or result.remaining != 0:
                transition_pipeline_axis(self.db, library, WRITE_STATE_FIELD, WRITE_NOT_WRITTEN)
                logger.warning(
                    "Library %s tag write finished without a full drain; "
                    "tag_write axis returned to not_written and Navidrome rescan skipped",
                    library.name,
                )
                return

        if remaining is not None and remaining > 0:
            transition_pipeline_axis(self.db, library, WRITE_STATE_FIELD, WRITE_NOT_WRITTEN)
            logger.warning(
                "Library %s tag write finished with %s file(s) still pending; "
                "tag_write axis returned to not_written and Navidrome rescan skipped",
                library.name,
                remaining,
            )
            return

        transition_pipeline_axis(self.db, library, WRITE_STATE_FIELD, WRITE_COMPLETE)
        logger.info("Library %s tag_write axis transitioned to written", library.name)
        if self._on_tags_written is not None:
            try:
                self._on_tags_written()
            except Exception:
                logger.exception("Post-write hook failed for library %s", library.name)

    def get_write_status(self, library: Library) -> dict[str, Any]:
        """Report pending tag writes and the latest tag-write job outcome for a library.

        Returns a dict with ``pending_count``, ``failed_count``, ``in_progress``,
        ``outcome`` and recovery hints. Only an explicit zero-remaining result
        counts as fully written (ADR-051).
        """
        pending_count = count_files_needing_reconciliation(self.db, library=library)
        task_status = self.bts.get_task_status(write_tags_task_id(library))
        in_progress = task_status is not None and task_status["status"] == "running"
        task_result = task_status.get("result") if task_status is not None else None
        task_error = task_status.get("error") if task_status is not None else None
        failed_count = task_result.failed if isinstance(task_result, WriteTagsResult) else 0
        requested_mode = (
            task_status.get("requested_mode", task_result.requested_mode)
            if task_status is not None and isinstance(task_result, WriteTagsResult)
            else task_result.requested_mode
            if isinstance(task_result, WriteTagsResult)
            else task_status.get("requested_mode", "none")
            if task_status is not None
            else "none"
        )
        selected_run_counts = (
            {
                "processed": task_result.processed,
                "failed": task_result.failed,
                "remaining": task_result.remaining,
            }
            if isinstance(task_result, WriteTagsResult)
            else None
        )

        task_state = task_status.get("status") if task_status is not None else None
        supplied_outcome = task_status.get("outcome") if task_status is not None else None
        supplied_counts = task_status.get("selected_run_counts") if task_status is not None else None
        supplied_evidence = task_status.get("evidence_class") if task_status is not None else None
        supplied_resumable = task_status.get("resumable") if task_status is not None else None
        supplied_action = task_status.get("recovery_action") if task_status is not None else None
        supplied_message = task_status.get("message_code") if task_status is not None else None
        if isinstance(supplied_counts, dict):
            selected_run_counts = supplied_counts
        if in_progress:
            outcome = "active"
            message_code = "TAG_WRITE_ACTIVE"
            resumable = True
            recovery_action = "retry"
        elif task_state == "cancelled":
            outcome = "cancelled"
            message_code = "TAG_WRITE_CANCELLED"
            resumable = True
            recovery_action = "retry"
            if isinstance(selected_run_counts, dict):
                selected_run_counts["cancelled"] = 1
        elif task_state == "error":
            outcome = "failed"
            message_code = "TAG_WRITE_FAILED"
            resumable = True
            recovery_action = "retry"
        elif isinstance(task_result, WriteTagsResult):
            # BTS completion is not success authority: only an explicit zero
            # remaining count is a full drain (ADR-051).
            outcome = "written" if task_result.outcome == "complete" and task_result.remaining == 0 else "partial"
            message_code = "TAG_WRITE_COMPLETE" if outcome == "written" else "TAG_WRITE_PARTIAL"
            resumable = outcome != "written"
            recovery_action = "none" if outcome == "written" else "retry"
        elif pending_count > 0:
            outcome = "not_written"
            message_code = "TAG_WRITE_PENDING"
            resumable = True
            recovery_action = "retry"
        else:
            outcome = "unavailable"
            message_code = "TAG_WRITE_STATUS_UNAVAILABLE"
            resumable = False
            recovery_action = "refresh_status"

        evidence_class: str | None = None
        if supplied_outcome in {
            "cancelled",
            "conflict",
            "indeterminate",
            "raced",
            "failed",
            "replacement",
            "deferred",
            "unavailable",
            "evicted",
        }:
            outcome = supplied_outcome
        if isinstance(supplied_evidence, str):
            evidence_class = supplied_evidence
        if isinstance(supplied_resumable, bool):
            resumable = supplied_resumable
        if isinstance(supplied_action, str):
            recovery_action = supplied_action
        if isinstance(supplied_message, str):
            message_code = supplied_message

        return {
            "pending_count": pending_count,
            "failed_count": failed_count,
            "in_progress": in_progress,
            "outcome": outcome,
            "requested_mode": requested_mode,
            "selected_run_counts": selected_run_counts,
            "resumable": resumable,
            "recovery_action": recovery_action,
            "message_code": message_code,
            "evidence_class": evidence_class,
            "error": task_error,
        }

    # ------------------------------------------------------------------
    # Format conversion
    # ------------------------------------------------------------------

    def start_format_conversion(
        self, library: Library, policy: FormatPolicy, *, folder: str | None = None, workers: int = 2
    ) -> str:
        """Admit and start converting a library's files (or one folder's) to *policy*'s format.

        The job holds the library's tag-write admission while it runs, so no
        scan or tag write touches the files meanwhile. Converted files already
        hold their tags; when it finishes, a tag write starts for any converted
        song whose tags changed mid-conversion.

        Raises:
            LibraryOperationConflict: The library is scanning, writing tags or
                still has songs waiting for tag extraction.
            ValueError: A conversion or tag clean is already running for this library.

        """

        def work(stop_event: threading.Event, progress: _JobProgress) -> ConversionResult:
            return convert_library_format_workflow(
                self.db,
                library,
                policy,
                folder=folder,
                stop_event=stop_event,
                progress=progress.update,
                workers=workers,
                worker_id=f"format-convert:{library.library_uuid}",
            )

        return self._start_format_job(
            library,
            kind="convert",
            folder=folder,
            target=policy.target_label,
            work=work,
            needs_write=lambda result: bool(result.converted),
        )

    def start_container_tag_clean(self, library: Library, *, folder: str | None = None) -> str:
        """Admit and start removing other containers' fields from a library's file tags.

        Runs in the conversion's slot (one of the two at a time per library) and,
        like it, holds the library's tag-write admission while it rewrites files.

        Raises:
            LibraryOperationConflict: The library is busy.
            ValueError: A conversion or tag clean is already running for this library.

        """

        def work(stop_event: threading.Event, progress: _JobProgress) -> TagCleanResult:
            return clean_container_tags_workflow(
                self.db,
                library,
                folder=folder,
                stop_event=stop_event,
                progress=progress.update,
                worker_id=f"format-clean:{library.library_uuid}",
            )

        return self._start_format_job(
            library, kind="clean", folder=folder, target="", work=work, needs_write=lambda _result: False
        )

    def _start_format_job(
        self,
        library: Library,
        *,
        kind: str,
        folder: str | None,
        target: str,
        work: Callable[[threading.Event, _JobProgress], _R],
        needs_write: Callable[[_R], bool],
    ) -> str:
        """Run one Curate → Formats job that rewrites a library's files under its tag-write admission.

        On success the tag-write axis goes back to where it was, or to
        not-written (and a tag write starts) when ``needs_write`` says so.
        """
        task_id = library_task_id(library, _CONVERT_OPERATION)
        if self._is_task_running(task_id):
            msg = f"A format job is already running for library {library.name!r}"
            raise ValueError(msg)
        previous = get_pipeline_state(self.db, library)
        previous_write_state = getattr(previous, WRITE_STATE_FIELD, WRITE_NOT_WRITTEN)
        self.db.library.regions.admit_tag_write(library)
        assert library.library_uuid is not None  # admission resolved the library
        progress = self._conversions[library.library_uuid] = _JobProgress()
        progress.update(kind=kind, folder=folder or "", target=target, started_at=now_ms().value)
        stop_event = threading.Event()

        def run() -> _R:
            try:
                result = work(stop_event, progress)
            except Exception as exc:
                progress.error = exc
                transition_pipeline_axis(self.db, library, WRITE_STATE_FIELD, WRITE_NOT_WRITTEN)
                raise
            progress.result = result
            if getattr(result, "cancelled", False):
                # Stopped: give the library back now (files already rewritten still need their
                # tags written), start nothing more, and end the job as cancelled.
                state = WRITE_NOT_WRITTEN if needs_write(result) else previous_write_state
                transition_pipeline_axis(self.db, library, WRITE_STATE_FIELD, state)
                raise TaskCancelledError(f"Format {kind} stopped", result=result)
            return result

        def on_complete(result: _R) -> None:
            if needs_write(result):
                transition_pipeline_axis(self.db, library, WRITE_STATE_FIELD, WRITE_NOT_WRITTEN)
                self._dispatch_write(library)
            else:
                transition_pipeline_axis(self.db, library, WRITE_STATE_FIELD, previous_write_state)

        try:
            return self.bts.start_task(
                ManagedTask(task_id=task_id, fn=run, stop_event=stop_event, on_complete=on_complete, daemon=False)
            )
        except Exception:
            transition_pipeline_axis(self.db, library, WRITE_STATE_FIELD, previous_write_state)
            raise

    def cancel_format_conversion(self, library: Library) -> bool:
        """Stop a library's conversion or tag clean after the files in hand. Returns whether one was running."""
        return bool(self.bts.cancel_task(library_task_id(library, _CONVERT_OPERATION)))

    def get_format_conversion_status(self, library: Library) -> dict[str, Any]:
        """Whether a format job is running for *library*, its progress, and the last run's result."""
        running = self._is_task_running(library_task_id(library, _CONVERT_OPERATION))
        job = self._conversions.get(library.library_uuid or "")
        if job is None:
            return {"running": running, "progress": {}, "result": None, "error": None}
        return {
            "running": running,
            "progress": job.snapshot(),
            "result": job.result,
            "error": str(job.error) if job.error else None,
        }

    # ------------------------------------------------------------------
    # Calibration generation
    # ------------------------------------------------------------------

    def trigger_calibration(self) -> None:
        """Advance analysed, not-calibrated libraries and start the right calibration job.

        With calibration data already present, apply it; otherwise generate
        histograms first (apply follows on success). While a calibration job runs
        the libraries stay not calibrated: they are not part of that run, and
        ``on_apply_complete`` starts the next one for them when it ends.
        """
        if self.is_calibration_generation_running() or self.is_calibration_apply_running():
            logger.info("Calibration is running; libraries awaiting calibration wait for the next run")
            return
        calibrating_count = self._claim_libraries_owing_calibration()
        if calibrating_count == 0:
            logger.info("No libraries awaiting calibration; skipping calibration trigger")
            return
        if len(self.db.ml.list_calibration_states()) > 0:
            logger.info("Calibration data exists; applying it to %s libraries", calibrating_count)
            self._start_calibration_apply()
            return
        logger.info("Generating calibration for %s libraries", calibrating_count)
        self.start_calibration_generation()

    def _claim_libraries_owing_calibration(self) -> int:
        """Move libraries whose analysis is complete from not calibrated to calibrating.

        A library still being analysed has songs that cannot be calibrated yet, so it is left alone.
        """
        analysed = {lib.library_uuid for lib in get_libraries_in_axis_state(self.db, ML_STATE_FIELD, ML_COMPLETE)}
        owed = [
            lib
            for lib in get_libraries_in_axis_state(self.db, CAL_STATE_FIELD, CAL_NOT_CALIBRATED)
            if lib.library_uuid in analysed
        ]
        for library in owed:
            transition_pipeline_axis(self.db, library, CAL_STATE_FIELD, CAL_IN_PROGRESS)
        return len(owed)

    def _release_calibrating_libraries(self) -> None:
        """Give libraries a calibration job claimed back, so a later trigger or restart can resume them."""
        bulk_transition_pipeline_axis(self.db, CAL_STATE_FIELD, CAL_IN_PROGRESS, CAL_NOT_CALIBRATED)

    def reapply_calibration(self) -> bool:
        """After songs were sent back to not calibrated, owe every library an apply and start it.

        The library axis has to follow the songs, or a restart or a refused start would leave
        songs waiting with nothing to resume them. Returns whether apply started.
        """
        bulk_transition_pipeline_axis(self.db, CAL_STATE_FIELD, CAL_COMPLETE, CAL_NOT_CALIBRATED)
        self.trigger_calibration()
        return self.is_calibration_apply_running()

    def resume_owed_calibration(self) -> bool:
        """At startup, start calibration for analysed libraries that are not calibrated.

        Calibration is otherwise only triggered when a worker sees a library's analysis finish, so a
        restart during Apply (recovered to not calibrated) would leave it stranded. Returns whether
        calibration was triggered.
        """
        analysed = {lib.library_uuid for lib in get_libraries_in_axis_state(self.db, ML_STATE_FIELD, ML_COMPLETE)}
        owed = [
            lib
            for lib in get_libraries_in_axis_state(self.db, CAL_STATE_FIELD, CAL_NOT_CALIBRATED)
            if lib.library_uuid in analysed
        ]
        if not owed:
            return False
        logger.info("Calibration owed for %s analysed libraries after startup", len(owed))
        self.trigger_calibration()
        return True

    def start_calibration_generation(self) -> bool:
        """Start histogram calibration generation. Returns False if it or apply is already running.

        Apply reads the calibration once at its start, so the two never run together.
        """
        if self._is_task_running(CALIBRATION_GENERATE_TASK_ID) or self._is_task_running(CALIBRATION_APPLY_TASK_ID):
            return False
        self._generation.reset()
        self._apply.reset()  # a new calibration replaces what the last one ended with
        stop_event = threading.Event()
        try:
            self.bts.start_task(
                ManagedTask(
                    task_id=CALIBRATION_GENERATE_TASK_ID,
                    fn=lambda: self._run_calibration_generation(stop_event),
                    stop_event=stop_event,
                    on_complete=lambda _r: self._on_calibration_generated(),
                    daemon=False,
                )
            )
        except ValueError:
            return False
        logger.info("Started histogram calibration generation")
        return True

    def _run_calibration_generation(self, stop_event: threading.Event) -> dict[str, Any]:
        try:
            result = generate_histogram_calibration_wf(
                db=self.db,
                models_dir=self.cfg.models_dir,
                progress_callback=self._generation.update,
                stop_event=stop_event,
            )
            if result.get("cancelled"):
                # Stopped: libraries waiting on this run go back to not calibrated, and no apply starts.
                self._generation.result = result
                bulk_transition_pipeline_axis(self.db, CAL_STATE_FIELD, CAL_IN_PROGRESS, CAL_NOT_CALIBRATED)
                raise TaskCancelledError("Calibration generation stopped", result=result)
            info = compute_reconciliation_info(self.db, result.get("global_version"))
            result["requires_reconciliation"] = info["requires_reconciliation"]
            result["affected_libraries"] = info["affected_libraries"]
            self._generation.result = result
            logger.info(
                "Calibration generation finished: %s ok, %s failed", result["heads_success"], result["heads_failed"]
            )
            return result
        except TaskCancelledError:
            raise
        except Exception as e:
            self._generation.error = e
            self._release_calibrating_libraries()
            raise

    def _on_calibration_generated(self) -> None:
        """Apply the new calibration; the libraries are marked calibrated when apply finishes.

        A run that produced nothing, or lost heads, leaves the libraries not calibrated and is shown as failed.
        """
        result = self._generation.result
        if result is None or result.get("heads_failed") != 0 or not result.get("heads_success"):
            failed = result.get("heads_failed") if result else 0
            self._generation.error = _NothingToApplyError(
                f"{failed} of the models' scores could not be measured; the log says why"
                if failed
                else "no model scores were found to measure"
            )
            logger.warning("Calibration not applied: %s", self._generation.error)
            self._release_calibrating_libraries()
            return
        if not self._start_calibration_apply():
            self._release_calibrating_libraries()

    def is_calibration_generation_running(self) -> bool:
        return self._is_task_running(CALIBRATION_GENERATE_TASK_ID)

    def get_calibration_generation_status(self) -> dict[str, Any]:
        """Lifecycle status plus per-head progress of calibration generation."""
        running = self.is_calibration_generation_running()
        status = {
            "running": running,
            "completed": self._generation.result is not None and not self._generation.result.get("cancelled"),
            "error": self._generation.reason,
            "result": self._generation.result,
        }
        if running:
            progress = self._generation.snapshot()
            total_heads = progress.get("total_heads", 0)
            # The index counts the head being measured, which is not finished yet.
            completed_heads = max((progress.get("current_head_index") or 1) - 1, 0)
            return {
                **status,
                "current_head": progress.get("current_head"),
                "current_head_index": progress.get("current_head_index"),
                "total_heads": total_heads,
                "completed_heads": completed_heads,
                "remaining_heads": max(total_heads - completed_heads, 0),
                "last_updated": None,
                "is_running": True,
            }
        total_heads = len(discover_heads_no_db(self.cfg.models_dir))
        completed = count_recent_calibration_states(self.db, now_ms().value - 24 * 60 * 60 * 1000)
        return {
            **status,
            "current_head": None,
            "current_head_index": None,
            "total_heads": total_heads,
            "completed_heads": completed,
            "remaining_heads": total_heads - completed,
            "last_updated": get_latest_calibration_state_updated_at(self.db),
            "is_running": False,
        }

    # ------------------------------------------------------------------
    # Calibration apply
    # ------------------------------------------------------------------

    def start_calibration_apply(self) -> bool:
        """Start applying calibration to tagged songs. Returns False if apply or generation is running.

        Generation changes the calibration apply reads once at its start, so the two never run together.
        """
        if self._is_task_running(CALIBRATION_GENERATE_TASK_ID):
            logger.warning("Calibration generation running; not starting apply")
            return False
        return self._start_calibration_apply()

    def _start_calibration_apply(self) -> bool:
        if self._is_task_running(CALIBRATION_APPLY_TASK_ID):
            logger.warning("Calibration apply already running")
            return False
        self._apply.reset()
        self._generation.error = None  # an earlier failure is over once an apply starts
        stop_event = threading.Event()
        try:
            self.bts.start_task(
                ManagedTask(
                    task_id=CALIBRATION_APPLY_TASK_ID,
                    fn=lambda: self._run_calibration_apply(stop_event),
                    stop_event=stop_event,
                    on_complete=self.on_apply_complete,
                    daemon=False,
                )
            )
        except ValueError:
            return False
        logger.info("Started calibration apply")
        return True

    def _mood_counts(self) -> Counter[tuple[str, str]]:
        """How many songs carry each (tier, mood) right now."""
        counts: Counter[tuple[str, str]] = Counter()
        for (name, value), songs in get_mood_value_counts(self.db).items():
            counts[(name.removeprefix("nom:mood-"), value)] += songs
        return counts

    def _run_calibration_apply(self, stop_event: threading.Event) -> ApplyCalibrationResult:
        try:
            before = self._mood_counts()
            libraries = [lib for lib in list_all_libraries(self.db) if lib.is_enabled]
            paths: list[str] = []
            for library in libraries:
                paths.extend(get_uncalibrated_tagged_song_paths(self.db, library))
            logger.info("Calibration apply: %d files need updating", len(paths))
            result = apply_calibration_wf(
                db=self.db,
                paths=paths,
                models_dir=self.cfg.models_dir,
                namespace=self.cfg.namespace,
                version_tag_key=self.cfg.version_tag_key,
                on_progress=self._apply.update,
                stop_event=stop_event,
            )
            self._apply.result = result
            if result.cancelled:
                # Stopped: the libraries are not fully calibrated, so the next trigger applies the rest.
                bulk_transition_pipeline_axis(self.db, CAL_STATE_FIELD, CAL_IN_PROGRESS, CAL_NOT_CALIBRATED)
                bulk_transition_pipeline_axis(self.db, CAL_STATE_FIELD, CAL_COMPLETE, CAL_NOT_CALIBRATED)
                raise TaskCancelledError("Calibration apply stopped", result=result)
            after = self._mood_counts()
            self._apply.update(
                mood_changes=[
                    {"tier": tier, "mood": mood, "before": before[key], "after": after[key]}
                    for key in sorted(set(before) | set(after))
                    if before[key] != after[key]
                    for tier, mood in [key]
                ]
            )
            return result
        except TaskCancelledError:
            raise
        except Exception as e:
            self._apply.error = e
            self._release_calibrating_libraries()
            raise

    def is_calibration_apply_running(self) -> bool:
        return self._is_task_running(CALIBRATION_APPLY_TASK_ID)

    def get_calibration_apply_status(self) -> dict[str, Any]:
        """Lifecycle status plus per-file progress of calibration apply."""
        running = self.is_calibration_apply_running()
        result = self._apply.result
        if running:
            status = "running"
        elif self._apply.error:
            status = "failed"
        elif result:
            status = "completed"
        else:
            status = "idle"
        progress = self._apply.snapshot()
        return {
            "status": status,
            "result": (
                {
                    "processed": result.processed,
                    "failed": result.failed,
                    "total": result.total,
                    "message": result.message,
                }
                if result
                else None
            ),
            "error": self._apply.reason,
            "total_files": progress.get("total_files", 0),
            "completed_files": progress.get("completed_files", 0),
            "current_file": progress.get("current_file"),
            "is_running": running,
            "mood_changes": progress.get("mood_changes", []),
        }

    def on_apply_complete(self, result: ApplyCalibrationResult | None = None) -> None:
        """Complete calibration and start auto-write after calibration apply.

        A library is calibrated only when none of its songs still waits: songs apply
        failed on, or that were analysed while apply ran, send it back to not calibrated.
        Libraries that became due during the run get their own run once this one has ended.
        """
        completed_count = 0
        demoted_count = 0
        for library in get_libraries_in_axis_state(self.db, CAL_STATE_FIELD, CAL_IN_PROGRESS):
            if count_uncalibrated_tagged_songs(self.db, library) == 0:
                transition_pipeline_axis(self.db, library, CAL_STATE_FIELD, CAL_COMPLETE)
                completed_count += 1
            else:
                transition_pipeline_axis(self.db, library, CAL_STATE_FIELD, CAL_NOT_CALIBRATED)
                demoted_count += 1
        if completed_count:
            logger.info(
                "Calibration apply completed; transitioned %s libraries to calibrated",
                completed_count,
            )
        if demoted_count:
            logger.warning("Calibration apply left songs uncalibrated in %s libraries", demoted_count)
        # Songs left over although none failed were analysed during the run, so they get their own run. A run
        # that failed on songs, or got nothing done while songs wait, would only repeat itself.
        if (result is None or not result.failed) and (not demoted_count or (result is not None and result.processed)):
            self._rerun_apply_for_new_libraries()

        calibrated_libraries = get_libraries_in_axis_state(self.db, CAL_STATE_FIELD, CAL_COMPLETE)
        for library in calibrated_libraries:
            if get_library_record(self.db, library) is None:
                # Library deleted while calibration apply was running; skip it
                # rather than re-dispatching a write task against removed state.
                logger.info("Library %s deleted during calibration apply; skipping write dispatch", library.name)
                continue
            state = get_pipeline_state(self.db, library)
            if getattr(state, WRITE_STATE_FIELD) == WRITE_IN_PROGRESS:
                continue  # Already writing

            library_auto_write = library.library_auto_write
            file_write_mode = library.file_write_mode
            if library_auto_write and file_write_mode != "none":
                logger.info(
                    "Library %s entering writing stage after calibration apply completion",
                    library.name,
                )
                self._dispatch_write(library)
            else:
                logger.info(
                    "Library %s calibrated; tag_write axis stays not_written (auto-write disabled)",
                    library.name,
                )

    def _rerun_apply_for_new_libraries(self) -> None:
        """Start the next calibration run for libraries that became due while this one ran.

        This runs inside the finishing apply task, which still counts as running, so the
        trigger waits for the task to end on its own thread.
        """
        analysed = {lib.library_uuid for lib in get_libraries_in_axis_state(self.db, ML_STATE_FIELD, ML_COMPLETE)}
        if not any(
            lib.library_uuid in analysed
            for lib in get_libraries_in_axis_state(self.db, CAL_STATE_FIELD, CAL_NOT_CALIBRATED)
        ):
            return

        def trigger_when_finished() -> None:
            deadline = internal_ms().value + CALIBRATION_RERUN_WAIT_S * 1000
            while self.is_calibration_apply_running() and internal_ms().value < deadline:
                time.sleep(0.05)
            try:
                self.trigger_calibration()
            except Exception:
                logger.exception("Failed to start the calibration run for libraries analysed during apply")

        threading.Thread(target=trigger_when_finished, daemon=True, name="CalibRerun").start()

    def snapshot(self) -> dict[str, Any]:
        """Everything the UI shows live: each library's pipeline and scan progress, and the calibration jobs.

        Cheap enough to compute every second; the event stream sends it only
        when it changes.
        """
        libraries = []
        for library in list_all_libraries(self.db):
            status = self.get_pipeline_status(library)
            scan = get_scan_state(self.db, library)
            libraries.append(
                {
                    "library_uuid": library.library_uuid,
                    "name": library.name,
                    "pipeline": asdict(status) if status is not None else None,
                    "scan": None
                    if scan is None
                    else {
                        "status": scan.status,
                        "files_found": scan.files_found,
                        "files_processed": scan.files_processed,
                        "error": scan.error,
                    },
                }
            )
        apply = self.get_calibration_apply_status()
        return {
            "libraries": libraries,
            "calibration": {
                "generating": self.is_calibration_generation_running(),
                "error": self._generation.reason or self._apply.reason,
                "applying": apply["is_running"],
                "apply_progress": {"done": apply["completed_files"], "total": apply["total_files"]},
            },
        }

    # ------------------------------------------------------------------
    # Status and recovery
    # ------------------------------------------------------------------

    def get_pipeline_status(self, library: Library) -> LibraryPipelineStatusDTO | None:
        """Return state-aware pipeline status details for a library.

        Queries all four pipeline axes (scan, ML, calibration, tag-write) and
        enriches with domain-specific counts (untagged files, uncalibrated tags,
        pending writes).

        Args:
            library: Domain ``Library`` (natural identity).

        Returns:
            ``LibraryPipelineStatusDTO`` with per-axis state and optional
            domain counts.

        """
        state = get_pipeline_state(self.db, library)

        untagged_count: int | None = None
        uncalibrated_count: int | None = None
        pending_write_count: int | None = None
        write_outcome: str | None = None

        if getattr(state, ML_STATE_FIELD) == ML_IN_PROGRESS:
            untagged_count = count_untagged_files(self.db, library)
        elif getattr(state, CAL_STATE_FIELD) in {CAL_NOT_CALIBRATED, CAL_IN_PROGRESS}:
            uncalibrated_count = count_uncalibrated_tagged_songs(self.db, library)
        elif getattr(state, WRITE_STATE_FIELD) in {WRITE_NOT_WRITTEN, WRITE_IN_PROGRESS}:
            reconcile_status = self.get_write_status(library)
            pending_write_count = int(reconcile_status["pending_count"])
            write_outcome = reconcile_status.get("outcome")

        return LibraryPipelineStatusDTO(
            library_id=library.name,
            scan_state=getattr(state, SCAN_STATE_FIELD, "not_scanned"),
            ml_state=getattr(state, ML_STATE_FIELD, "not_ML_processed"),
            calibration_state=getattr(state, CAL_STATE_FIELD, "not_calibrated"),
            tag_write_state=getattr(state, WRITE_STATE_FIELD, "not_written"),
            untagged_count=untagged_count,
            uncalibrated_count=uncalibrated_count,
            pending_write_count=pending_write_count,
            write_outcome=write_outcome,
            library_auto_write=library.library_auto_write,
            file_write_mode=library.file_write_mode,
        )

    def recover_stale_states(self) -> dict[str, int]:
        """Recover pipeline states that require missing BTS tasks.

        Per-axis recovery:
        - scan: scanning with no task → not_scanned
        - calibration: calibrating with no task → not_calibrated
        - tag_write: writing with no task → not_written

        Returns:
            Dict with counts per axis: ``{"scanning": int, "calibrating": int,
            "writing": int}``.

        """
        recovery_counts: dict[str, int] = {
            "scanning": 0,
            "calibrating": 0,
            "writing": 0,
        }

        # Recover stale scanning
        scanning_libraries = get_libraries_in_axis_state(self.db, SCAN_STATE_FIELD, SCAN_IN_PROGRESS)
        stale_scanning = [
            library for library in scanning_libraries if not self._is_task_running(library_task_id(library, "scan"))
        ]
        for library in stale_scanning:
            transition_pipeline_axis(self.db, library, SCAN_STATE_FIELD, SCAN_NOT_SCANNED)
            try:
                update_scan_progress(
                    self.db,
                    library,
                    status="error",
                    scan_error="Scan interrupted by server restart",
                )
            except ValueError:
                logger.warning(
                    "Could not record restart interruption for library %s: scan row is missing",
                    library.name,
                )
        recovery_counts["scanning"] = len(stale_scanning)
        if stale_scanning:
            logger.info("Recovered %s stale scanning libraries to not_scanned", len(stale_scanning))

        # Recover stale calibrating
        if not self._is_task_running(CALIBRATION_GENERATE_TASK_ID):
            count = bulk_transition_pipeline_axis(
                self.db,
                CAL_STATE_FIELD,
                CAL_IN_PROGRESS,
                CAL_NOT_CALIBRATED,
            )
            recovery_counts["calibrating"] = count
            if count > 0:
                logger.info("Recovered %s stale calibrating libraries to not_calibrated", count)

        # Recover stale writing
        writing_libraries = get_libraries_in_axis_state(self.db, WRITE_STATE_FIELD, WRITE_IN_PROGRESS)
        for library in writing_libraries:
            if self._is_task_running(write_tags_task_id(library)) or self._is_task_running(
                library_task_id(library, _CONVERT_OPERATION)
            ):
                continue
            transition_pipeline_axis(self.db, library, WRITE_STATE_FIELD, WRITE_NOT_WRITTEN)
            recovery_counts["writing"] += 1
            logger.info("Recovered stale writing library %s to not_written", library.name)

        return recovery_counts

    def clear_work_dirs(self) -> int:
        """Empty every library's Nomarr work folder; call at startup, before any write starts.

        Whatever is there was left by a write or conversion that never finished. Backups
        whose original is missing are kept (see ``clear_work_dir``). Returns files removed.
        """
        removed = 0
        for library in self.db.library.list_libraries():
            cleared = clear_work_dir(Path(library.root_path))
            if cleared.removed:
                logger.info("Removed %d unfinished-write files from %s's work folder", cleared.removed, library.name)
            removed += cleared.removed
        return removed

    def recover_stale_heartbeats(self, timeout_ms: int = 300000) -> int:
        """Recover scanning libraries with stale heartbeats.

        Args:
            timeout_ms: Maximum age of heartbeat in milliseconds before considered stale.
                Defaults to 300000 (5 minutes).

        Returns:
            Number of libraries recovered.

        """
        scanning_libraries = get_libraries_in_axis_state(self.db, SCAN_STATE_FIELD, SCAN_IN_PROGRESS)
        recovered = 0
        for library in scanning_libraries:
            if is_scan_stale(self.db, library, timeout_ms):
                self.bts.cancel_task(library_task_id(library, "scan"))  # a stalled scan that is still alive
                transition_pipeline_axis(self.db, library, SCAN_STATE_FIELD, SCAN_NOT_SCANNED)
                try:
                    update_scan_progress(
                        self.db,
                        library,
                        scan_error="Scan timed out: no heartbeat received",
                    )
                except ValueError:
                    logger.warning(
                        "Could not record heartbeat timeout for library %s: scan row is missing",
                        library.name,
                    )
                recovered += 1
                logger.warning(
                    "Recovered scanning library %s due to stale heartbeat",
                    library.name,
                )
        return recovered

    def _is_task_running(self, task_id: str) -> bool:
        """Return whether the given BTS task currently exists and is running."""
        task_status = self.bts.get_task_status(task_id)
        return task_status is not None and task_status.get("status") == "running"
