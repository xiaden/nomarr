"""Tag-write reconciliation: drain a library's pending file tag writes.

Run by the pipeline service as the tag-write background job. Each batch claims
pending songs, writes their tags through ``write_file_tags_workflow`` on
``WRITE_CONCURRENCY`` threads, and applies staged replacements once ordinary
candidates are exhausted.

Writes run in parallel because each one is a network round trip on a NAS-backed
library (copy the file, save tags, swap it in): one file at a time spent most of
its time waiting. Accounting (counts, exclusions, retries) stays on the calling
thread.
"""

from __future__ import annotations

import logging
import posixpath
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, Literal

from nomarr.components.library.folder_analysis_comp import measure_folder
from nomarr.components.library.library_scan_file_ops_comp import keep_folder_cache_after_own_writes
from nomarr.components.library.reconciliation_comp import (
    claim_files_for_reconciliation,
    count_files_needing_reconciliation,
    release_claim,
)
from nomarr.components.tagging.file_tag_names_comp import load_file_tag_names
from nomarr.helpers.constants.concurrency_limits import WRITE_CONCURRENCY
from nomarr.helpers.constants.retry_policy import MAX_WRITE_ATTEMPTS
from nomarr.helpers.dto.library_dto import WriteTagsResult
from nomarr.helpers.exceptions import LibraryOperationConflict, TaskCancelledError
from nomarr.workflows.processing.write_file_tags_wf import write_file_tags_workflow

if TYPE_CHECKING:
    import threading

    from nomarr.helpers.dataclasses.library_dataclass import Library
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.helpers.dto.library_dto import WriteOutcome
    from nomarr.helpers.fs_contract import FsFact
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)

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


def _failure_reason(outcome: WriteOutcome | None, fact: FsFact | None) -> str:
    """The reason a write failed: its outcome, else the filesystem fact's kind and errno."""
    if outcome is not None:
        return outcome
    if fact is not None:
        return f"{fact.kind}, errno {fact.errno}"
    return "unknown"


# Returned by a write that was handed back because the run was stopped before it began.
_NOT_STARTED = object()


def reconcile_tags_batch(
    db: Database,
    library: Library,
    batch_size: int = 100,
    namespace: str = "nom",
    *,
    exclude_locators: set[SongIdentity] | None = None,
    retry_counts: dict[SongIdentity, int] | None = None,
    requested_mode: Literal["none", "files", "database"] = "none",
    replacement_stage: list[tuple[SongIdentity, Any]] | None = None,
    stop_event: threading.Event | None = None,
) -> WriteTagsResult:
    """Execute one admitted write batch without reacquiring lifecycle state.

    Once ``stop_event`` is set, files that have not started are handed back
    unwritten; the writes already in flight finish.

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
    current_library = db.library.get_library(library)
    if current_library is None:
        raise LookupError(f"Library {library.name!r} no longer exists")
    target_mode = current_library.file_write_mode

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
        db,
        library=library,
        worker_id=worker_id,
        batch_size=batch_size,
        exclude_locators=exclude_locators or (),
    )

    # Loaded once for the batch; an empty batch needs no mapping.
    file_names = load_file_tag_names(db) if claimed_files else None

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
            if attempts >= MAX_WRITE_ATTEMPTS and exclude_locators is not None:
                exclude_locators.add(file_key)

    # ``claim_files_for_reconciliation`` returns typed ``SongStateCandidate`` values;
    # each candidate already carries the locator to re-address, so no path/identity is
    # reconstructed at this boundary (ADR-048; locator-addressing contract). A missing library UUID
    # yields no candidates from the claim read, so the loop is a no-op for that case.
    def _write_one(file_key: SongIdentity) -> Any:
        """Write one claimed file; releases its claim on failure. Runs on a pool thread."""
        if stop_event is not None and stop_event.is_set():
            release_claim(db, file_key, worker_id)
            db.release_thread_session()
            return _NOT_STARTED
        try:
            result = write_file_tags_workflow(
                db=db,
                file_key=file_key,
                worker_id=worker_id,
                target_mode=target_mode,
                namespace=namespace,
                requested_mode=requested_mode,
                replacement_stage=replacement_stage,
                file_names=file_names,
            )
            if not result.success:
                release_claim(db, file_key, worker_id)
            return result
        except LibraryOperationConflict:
            raise
        except Exception:
            logger.exception("[reconcile] Error processing locator: %s", file_key)
            try:
                release_claim(db, file_key, worker_id)
            except Exception as release_err:
                logger.warning("[reconcile] Failed to release claim: %s", release_err, exc_info=True)
            return None
        finally:
            db.release_thread_session()

    # Our renames move each written folder's mtime. Read every folder before its first
    # write and after its last, then carry the scan cache over, so the next quick scan
    # still skips folders that only we changed.
    library_root = Path(current_library.root_path)
    folder_of = {candidate.identity: posixpath.dirname(candidate.song.normalized_path) for candidate in claimed_files}
    writes_left = Counter(folder_of.values())
    folder_before = {folder: measure_folder(library_root / folder) for folder in writes_left if folder}

    def _folder_done(file_key: SongIdentity) -> None:
        folder = folder_of[file_key]
        writes_left[folder] -= 1
        if writes_left[folder] == 0 and folder:
            keep_folder_cache_after_own_writes(
                db, library, folder, folder_before[folder], measure_folder(library_root / folder)
            )

    conflict: LibraryOperationConflict | None = None
    with ThreadPoolExecutor(max_workers=WRITE_CONCURRENCY, thread_name_prefix="tag-write") as pool:
        futures = {pool.submit(_write_one, candidate.identity): candidate.identity for candidate in claimed_files}
        for future in as_completed(futures):
            file_key = futures[future]
            _folder_done(file_key)
            if future.cancelled():
                # Never started after a conflict: hand its claim back.
                try:
                    release_claim(db, file_key, worker_id)
                except Exception as release_err:
                    logger.warning("[reconcile] Failed to release claim: %s", release_err, exc_info=True)
                continue
            try:
                result = future.result()
            except LibraryOperationConflict as exc:
                # Stop starting new writes; the ones in flight finish, then the conflict propagates.
                conflict = conflict or exc
                for pending in futures:
                    pending.cancel()
                continue
            if result is _NOT_STARTED:
                continue
            if result is None:
                # The attempt counter is incremented independently of the best-effort
                # release, so a failed release cannot break termination.
                failed += 1
                _record_failure(file_key, None)
            elif result.success:
                if getattr(result, "terminal_outcome", None) == "replaced":
                    if exclude_locators is not None:
                        exclude_locators.add(file_key)
                    # The workflow already appended the staged replacement
                    # to the shared run-local list; do not enqueue it twice.
                else:
                    processed += 1
            elif result.outcome == "modified_externally":
                logger.debug("[reconcile] Skipping modified file; will retry after rescan")
                # Benign skip: release and exclude, but do not count as failed.
                _record_failure(file_key, result)
            else:
                failed += 1
                logger.warning(
                    "[reconcile] Failed to write tags (%s) for locator: %s",
                    _failure_reason(result.outcome, result.fs_fact),
                    file_key,
                )
                _record_failure(file_key, result)
    if conflict is not None:
        raise conflict

    # Apply staged replacements only after the ordinary candidate set is
    # exhausted. The persistence intent atomically removes/re-adds the row;
    # the initialized replacement remains for later hydration. Replacement
    # locators are deliberately retained in accounting: the re-added row has
    # fresh not_hydrated/not_written debt and is not a physical write success.
    replacement_debt: set[SongIdentity] = set()
    if replacement_stage:
        replacement = getattr(db.library, "replace_song_for_reimport", None)
        for file_key, replacement_input in replacement_stage[:]:
            try:
                if replacement is None:
                    raise LookupError("replacement intent unavailable")
                replacement(file_key, replacement_input)
                replacement_debt.add(file_key)
            except LookupError, OSError, RuntimeError, ValueError, TypeError:
                failed += 1
            finally:
                replacement_stage.remove((file_key, replacement_input))

    # Count the persisted pending union without run-local exclusions. This
    # keeps ordinary failures visible. A replacement is fresh lifecycle debt
    # even when the persistence counter cannot observe it in this transaction,
    # so retain one explicit unit of debt for each successful replacement.
    remaining = count_files_needing_reconciliation(db, library=library, exclude_locators=replacement_debt)
    remaining += len(replacement_debt)

    logger.info(f"[reconcile] Library {library.name}: processed={processed}, failed={failed}, remaining={remaining}")

    return WriteTagsResult(
        processed=processed,
        remaining=remaining,
        failed=failed,
        outcome="complete" if remaining == 0 else "partial",
        requested_mode=requested_mode,
    )


def reconcile_library_tags_workflow(
    db: Database,
    library: Library,
    stop_event: threading.Event,
    requested_mode: Literal["none", "files", "database"] = "none",
) -> WriteTagsResult:
    """Drain an admitted library's pending tag writes in bounded batches.

    Exits in one of three ways: nothing pending (complete), pending work with
    no eligible candidate left in this run (partial), or ``stop_event`` set
    with work outstanding (raises ``TaskCancelledError`` carrying the last
    batch result). Exclusions and retry counts are run-local, so each run gets
    a fresh attempt budget.
    """
    exclude: set[SongIdentity] = set()
    retry_counts: dict[SongIdentity, int] = {}
    last_result = WriteTagsResult(processed=0, remaining=0, failed=0, requested_mode=requested_mode)
    while not stop_event.is_set():
        result = reconcile_tags_batch(
            db,
            library,
            exclude_locators=exclude,
            retry_counts=retry_counts,
            requested_mode=requested_mode,
            stop_event=stop_event,
        )
        last_result = result
        if result.remaining == 0:
            return last_result
        # Single owner of the exclusion-aware eligibility count. Leases are
        # not excluded, so a concurrently held candidate keeps the loop
        # waiting rather than manufacturing a false partial.
        eligible_remaining = count_files_needing_reconciliation(db, library, exclude_locators=exclude)
        if eligible_remaining == 0:
            return last_result
        stop_event.wait(_INTER_ATTEMPT_DELAY_SECONDS)
    # The loop exited before reconciliation drained. This is cooperative
    # cancellation with pending work: raise so BTS records "cancelled"
    # instead of "complete" and does not run on_complete (which would
    # otherwise mark the write axis written).
    raise TaskCancelledError("Write cancelled with pending work remaining", result=last_result)
