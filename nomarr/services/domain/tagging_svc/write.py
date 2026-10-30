"""File tag I/O and reconciliation operations for TaggingService."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Final, Literal

from nomarr.components.library.reconciliation_comp import (
    claim_files_for_reconciliation,
    count_files_needing_reconciliation,
    release_claim,
)
from nomarr.helpers import ManagedTask
from nomarr.helpers.dto.library_dto import WriteTagsResult
from nomarr.helpers.exceptions import LibraryOperationConflict, TaskCancelledError
from nomarr.services.domain.library_svc.task_ids import write_tags_task_id
from nomarr.workflows.library.file_tags_io_wf import read_file_tags_workflow, remove_file_tags_workflow
from nomarr.workflows.processing.write_file_tags_wf import write_file_tags_workflow

if TYPE_CHECKING:
    import threading
    from collections.abc import Callable

    from nomarr.helpers.dataclasses.library_dataclass import Library
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.helpers.dto.library_dto import WriteOutcome
    from nomarr.helpers.fs_contract import FsFact
    from nomarr.persistence.db import Database
    from nomarr.services.infrastructure.background_tasks_svc import BackgroundTaskService


logger = logging.getLogger(__name__)

# Bounded run-local per-file retry policy (ADR-051 item 1; DD §1). A locator is
# attempted at most ``_MAX_WRITE_ATTEMPTS`` times per run; budget exhaustion enters
# the run-scoped exclusion set. The inter-attempt delay is fixed, bounded, in-run
# only, and cancellation-responsive via ``stop_event.wait``. There is no persistent
# cooldown, scheduler, background-task-level retry machinery, or durable ledger.
_MAX_WRITE_ATTEMPTS: Final[int] = 3
_INTER_ATTEMPT_DELAY_SECONDS: Final[float] = 1.0


def _is_retryable(fact: FsFact | None, outcome: WriteOutcome | None) -> bool:
    """Decide whether a failed tag write may be re-attempted within the same run.

    The single non-retryable predicate over the canonical structured outcome
    (ADR-051 item 1; DD §A2.1). Non-retryable iff the outcome is
    ``modified_externally`` (semantic conflict), ``probe_unsupported``
    (deterministic), or a known domain miss (``song_record_missing`` /
    ``library_unresolved``), or the fact corroborates absence, or the fact kind is
    ``invalid_path`` / ``wrong_resource_type``. Everything else
    (transient/storage/permission/unconfirmed kinds, ``audio_sanity_failed``,
    ``probe_failed_transient``, ``write_failed``, and ``None``/unknown) is
    retryable-bounded — the fail-safe default. This function never inspects an
    error string.
    """
    non_retryable = (
        outcome == "modified_externally"
        or outcome == "probe_unsupported"
        or outcome == "song_record_missing"
        or outcome == "library_unresolved"
        or (fact is not None and fact.presence == "absent")
        or (fact is not None and fact.kind in {"invalid_path", "wrong_resource_type"})
    )
    return not non_retryable


class TaggingWriteMixin:
    """Mixin providing file tag I/O and reconciliation methods."""

    db: Database
    _bts: BackgroundTaskService

    def read_file_tags(self, path: str, namespace: str) -> dict[str, Any]:
        """Read tags from an audio file.

        Args:
            path: Absolute file path
            namespace: Tag namespace to filter by

        Returns:
            Dictionary of tag_key -> value(s)

        Raises:
            ValueError: If path is invalid
            RuntimeError: If file cannot be read

        """
        return read_file_tags_workflow(db=self.db, path=path, namespace=namespace)

    def remove_file_tags(self, path: str, namespace: str) -> int:
        """Remove all namespaced tags from an audio file.

        Args:
            path: Absolute file path
            namespace: Tag namespace to remove

        Returns:
            Number of tags removed

        Raises:
            ValueError: If path is invalid
            RuntimeError: If file cannot be modified

        """
        return remove_file_tags_workflow(db=self.db, path=path, namespace=namespace)

    def write_tags_to_files(
        self,
        library: Library,
        batch_size: int = 100,
        namespace: str = "nom",
        *,
        exclude_locators: set[SongIdentity] | None = None,
        retry_counts: dict[SongIdentity, int] | None = None,
    ) -> WriteTagsResult:
        """Write pending file tags for a library based on its file_write_mode.

        Claims files with mismatched projection state and writes tags according
        to the library's current mode and calibration. This handles:
        - Mode changes (e.g., switching from "full" to "minimal")
        - Calibration updates (new mood tag values)
        - New ML results (files analyzed but never written)

        Args:
            library: Domain ``Library`` (natural identity) to write.
            batch_size: Number of files to process per batch
            namespace: Tag namespace (default: "nom")
            exclude_locators: Run-owned exclusion set used as the claim filter. When
                provided, non-retryable failures and retry-budget exhaustion add the
                locator to it in place. ``None`` (the single-pass caller) creates no
                run-local state.
            retry_counts: Run-owned per-locator attempt counter, mutated in place for
                retryable failures. ``None`` disables retry accounting.

        Returns:
            WriteTagsResult with processed, remaining (the plain, non-exclusion-aware
            pending count), failed, and outcome (``"complete"`` only when nothing is
            pending).

        """
        self.db.library.regions.admit_tag_write(library)
        return self._write_admitted_tags_to_files(
            library,
            batch_size=batch_size,
            namespace=namespace,
            exclude_locators=exclude_locators,
            retry_counts=retry_counts,
        )

    def _write_admitted_tags_to_files(
        self,
        library: Library,
        batch_size: int = 100,
        namespace: str = "nom",
        *,
        exclude_locators: set[SongIdentity] | None = None,
        retry_counts: dict[SongIdentity, int] | None = None,
        requested_mode: Literal["none", "files", "database"] = "none",
        replacement_stage: list[tuple[SongIdentity, Any]] | None = None,
    ) -> WriteTagsResult:
        """Execute one admitted write batch without reacquiring lifecycle state.

        Modified files whose fingerprint differs are appended to the shared
        ``replacement_stage`` while ordinary candidates are processed. Staged
        replacements are applied only after that candidate set is exhausted;
        their old locators are excluded from further work in the same run. A
        successful replacement recreates the song with initialized
        ``not_hydrated``/``not_written`` debt, so it is not added to
        ``processed`` as a physical tag-write success. The fresh replacement
        debt is added explicitly to ``remaining`` and can produce a partial
        result even when the persisted pending counter has not yet observed it.
        """
        if replacement_stage is None:
            replacement_stage = []
        # Re-read the persisted mode: a caller-held ``Library`` snapshot (for
        # example a pipeline dispatch captured before a mode change) must never
        # write under a superseded mode after admission.
        current_library = self.db.library.get_library(library)
        if current_library is None:
            raise LookupError(f"Library {library.name!r} no longer exists")
        target_mode = current_library.file_write_mode
        calibration_hash = self.db.app.get_calibration_version()
        has_calibration = bool(calibration_hash)

        # Reconciliation claims are owned by the persisted library UUID. A
        # pre-persistence UUID-less library cannot construct a valid worker
        # identity, so it has no reconciliation work to claim.
        persisted_library_uuid = library.library_uuid
        if persisted_library_uuid is None:
            return WriteTagsResult(
                processed=0,
                remaining=0,
                failed=0,
                outcome="complete",
                requested_mode=requested_mode,
            )
        worker_id = f"reconcile:{persisted_library_uuid}"
        claimed_files = claim_files_for_reconciliation(
            self.db,
            library=library,
            worker_id=worker_id,
            batch_size=batch_size,
            exclude_locators=exclude_locators or (),
        )

        processed = 0
        failed = 0

        def _record_failure(file_key: SongIdentity, result: Any | None) -> None:
            """Apply the run-local retry/exclusion accounting for one non-success."""
            fact = result.fs_fact if result is not None else None
            outcome = result.outcome if result is not None else None
            if not _is_retryable(fact, outcome):
                if exclude_locators is not None:
                    exclude_locators.add(file_key)
                return
            if retry_counts is not None:
                attempts = retry_counts.get(file_key, 0) + 1
                retry_counts[file_key] = attempts
                if attempts >= _MAX_WRITE_ATTEMPTS and exclude_locators is not None:
                    exclude_locators.add(file_key)

        # ``claim_files_for_reconciliation`` returns typed ``SongStateCandidate`` values;
        # each candidate already carries the locator to re-address, so no path/identity is
        # reconstructed at this boundary (ADR-048; locator-addressing contract). A missing library UUID
        # yields no candidates from the claim read, so the loop is a no-op for that case.
        for candidate in claimed_files:
            file_key = candidate.identity
            try:
                result = write_file_tags_workflow(
                    db=self.db,
                    file_key=file_key,
                    worker_id=worker_id,
                    target_mode=target_mode,
                    has_calibration=has_calibration,
                    namespace=namespace,
                    requested_mode=requested_mode,
                    replacement_stage=replacement_stage,
                )
                if result.success:
                    if getattr(result, "terminal_outcome", None) == "replaced":
                        if exclude_locators is not None:
                            exclude_locators.add(file_key)
                        # The workflow already appended the staged replacement
                        # to the shared run-local list; do not enqueue it twice.
                    else:
                        processed += 1
                elif result.outcome == "modified_externally":
                    logger.debug("[reconcile] Skipping modified file; will retry after rescan")
                    release_claim(self.db, file_key, worker_id)
                    # Benign skip: release and exclude, but do not count as failed.
                    _record_failure(file_key, result)
                else:
                    failed += 1
                    release_claim(self.db, file_key, worker_id)
                    logger.warning("[reconcile] Failed to write tags for locator: %s", file_key)
                    _record_failure(file_key, result)
            except LibraryOperationConflict:
                raise
            except Exception as e:
                failed += 1
                logger.exception("[reconcile] Error processing locator: %s", e)
                try:
                    release_claim(self.db, file_key, worker_id)
                except Exception as release_err:
                    logger.warning("[reconcile] Failed to release claim: %s", release_err, exc_info=True)
                # The attempt counter is incremented independently of the best-effort
                # release, so a failed release cannot break termination.
                _record_failure(file_key, None)

        # Apply staged replacements only after the ordinary candidate set is
        # exhausted. The persistence intent atomically removes/re-adds the row;
        # the initialized replacement remains for later hydration. Replacement
        # locators are deliberately retained in accounting: the re-added row has
        # fresh not_hydrated/not_written debt and is not a physical write success.
        replacement_debt: set[SongIdentity] = set()
        if replacement_stage:
            replacement = getattr(self.db.library, "replace_song_for_reimport", None)
            for file_key, replacement_input in replacement_stage[:]:
                try:
                    if replacement is None:
                        raise LookupError("replacement intent unavailable")
                    replacement(file_key, replacement_input)
                    replacement_debt.add(file_key)
                except (LookupError, OSError, RuntimeError, ValueError, TypeError):
                    failed += 1
                finally:
                    replacement_stage.remove((file_key, replacement_input))

        # Count the persisted pending union without run-local exclusions. This
        # keeps ordinary failures visible. A replacement is fresh lifecycle debt
        # even when the persistence counter cannot observe it in this transaction,
        # so retain one explicit unit of debt for each successful replacement.
        remaining = count_files_needing_reconciliation(self.db, library=library, exclude_locators=replacement_debt)
        remaining += len(replacement_debt)

        logger.info(
            f"[reconcile] Library {library.name}: processed={processed}, failed={failed}, remaining={remaining}"
        )

        return WriteTagsResult(
            processed=processed,
            remaining=remaining,
            failed=failed,
            outcome="complete" if remaining == 0 else "partial",
            requested_mode=requested_mode,
        )

    def start_write_tags_background(
        self,
        library: Library,
        stop_event: threading.Event,
        on_complete: Callable[[WriteTagsResult], None] | None = None,
        *,
        admitted: bool = False,
        requested_mode: Literal["none", "files", "database"] = "none",
    ) -> str:
        """Dispatch a non-blocking background write-tags loop for a library.

        Starts a managed background task that drives the bounded three-exit loop:

        1. ``remaining == 0`` → return the drained result (``outcome="complete"``);
        2. no eligible candidate remains while work is still pending
           (``eligible_remaining == 0 and remaining > 0``) → return a partial
           result (``outcome="partial"``) so the task still reaches BTS
           ``complete`` and ``on_complete`` fires with a partial signal;
        3. ``stop_event`` set with work outstanding → raise ``TaskCancelledError``
           so the background task service records ``cancelled`` and skips
           ``on_complete``.

        Run-local ``exclude`` and ``retry_counts`` are created fresh per dispatch
        and never persisted, so an independently triggered run gets a fresh attempt
        budget. A retryable failure is re-attempted at most ``_MAX_WRITE_ATTEMPTS``
        times before entering the run exclusion set; a non-retryable failure is
        excluded immediately.

        Args:
            library: Domain ``Library`` (natural identity) to write.
            stop_event: Cooperative cancellation event. The background loop exits
                when this event is set.
            on_complete: Optional callback invoked with the completed
                ``WriteTagsResult`` after the loop terminates without outstanding
                eligible work. It runs for both full-drain completion and partial
                terminal completion, and is skipped on cancellation.
            admitted: Whether the caller has already completed tag-write admission.
            requested_mode: Recovery mode for the run. ``"none"`` uses the normal
                write path, ``"files"`` permits same-fingerprint file rebaselining
                and retry, and ``"database"`` refreshes database metadata from a
                same-fingerprint external file.

        Returns:
            Task ID string in the form ``"write_tags:{library.name}"`` returned by
            the background task service. Use this ID for status polling and
            cancellation.

        """
        # Admission completes before BTS dispatch; the background loop reuses
        # that durable lifecycle state for each bounded batch. Pipeline callers
        # may pass ``admitted`` when they own the same pre-dispatch admission.
        if not admitted:
            self.db.library.regions.admit_tag_write(library)
        task_id = write_tags_task_id(library)

        def _task() -> WriteTagsResult:
            exclude: set[SongIdentity] = set()
            retry_counts: dict[SongIdentity, int] = {}
            last_result = WriteTagsResult(processed=0, remaining=0, failed=0, requested_mode=requested_mode)
            while not stop_event.is_set():
                result = self._write_admitted_tags_to_files(
                    library,
                    exclude_locators=exclude,
                    retry_counts=retry_counts,
                    requested_mode=requested_mode,
                )
                last_result = result
                if result.remaining == 0:
                    return last_result
                # Single owner of the exclusion-aware eligibility count. Leases are
                # not excluded, so a concurrently held candidate keeps the loop
                # waiting rather than manufacturing a false partial.
                eligible_remaining = count_files_needing_reconciliation(self.db, library, exclude_locators=exclude)
                if eligible_remaining == 0:
                    return last_result
                stop_event.wait(_INTER_ATTEMPT_DELAY_SECONDS)
            # The loop exited before reconciliation drained. This is cooperative
            # cancellation with pending work: raise so BTS records "cancelled"
            # instead of "complete" and does not run on_complete (which would
            # otherwise mark the write axis written).
            raise TaskCancelledError("Write cancelled with pending work remaining", result=last_result)

        return self._bts.start_task(
            ManagedTask(
                task_id=task_id,
                fn=_task,
                stop_event=stop_event,
                on_complete=on_complete,
                requested_mode=requested_mode,
                daemon=True,
            ),
        )

    def get_reconcile_status(self, library: Library) -> dict[str, Any]:
        """Get reconciliation status for a library.

        Args:
            library: Domain ``Library`` (natural identity).

        Returns:
            Dict with pending_count, failed_count, in_progress, and outcome
            (``"running"`` / ``"complete"`` / ``"partial"``). The no-usable-result
            default is conservative: ``pending_count > 0`` → ``"partial"``,
            ``0`` → ``"complete"``.

        """
        pending_count = count_files_needing_reconciliation(self.db, library=library)
        task_status = self._bts.get_task_status(write_tags_task_id(library))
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
