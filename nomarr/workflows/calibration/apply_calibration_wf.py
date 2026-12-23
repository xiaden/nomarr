"""Apply calibration to all tagged library files."""

from __future__ import annotations

import logging
import math
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING, Protocol

from nomarr.components.library.library_song_state_comp import transition_song_state
from nomarr.components.ml.calibration.ml_calibration_state_comp import (
    get_calibration_version,
    load_calibration_lookup,
    load_head_thresholds,
    update_file_calibration_hashes_batch,
)
from nomarr.components.ml.onnx.ml_discovery_comp import discover_heads
from nomarr.helpers.constants.file_states import STATE_TAGS_CURRENT, STATE_TAGS_NOT_FRESH
from nomarr.helpers.dto.calibration_dto import WriteCalibratedTagsParams
from nomarr.helpers.dto.recalibration_dto import ApplyCalibrationResult
from nomarr.helpers.time_helper import internal_ms
from nomarr.workflows.calibration.write_calibrated_tags_wf import BatchContext, write_calibrated_tags_wf

if TYPE_CHECKING:
    import threading

    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.db import Database


logger = logging.getLogger(__name__)


class ApplyProgressCallback(Protocol):
    """Callback protocol for reporting apply-calibration progress."""

    def __call__(
        self,
        *,
        completed_files: int,
        total_files: int,
        current_file: str,
    ) -> None: ...


def apply_calibration_wf(
    *,
    db: Database,
    paths: list[str],
    models_dir: str,
    namespace: str,
    version_tag_key: str,
    calibrate_heads: bool,
    on_progress: ApplyProgressCallback | None = None,
    max_write_workers: int = 4,
    prefetch_chunk_size: int = 1000,
    stop_event: threading.Event | None = None,
) -> ApplyCalibrationResult:
    """Apply calibration to all tagged library files.

    Iterates over every file path, applies calibrated tags via
    write_calibrated_tags_wf, and tracks success/failure counts.

    Pre-computes invariant data (heads, calibrations, library roots) once
    before the loop to avoid redundant DB queries and filesystem scans.

    Concurrent per-file calibration compute runs via a ThreadPoolExecutor (default 4
    workers); the DB flush is sequential and filesystem writes are a later reconcile
    stage.

    Paths are processed in chunks of `prefetch_chunk_size` (default 1000) to
    bound peak RAM usage and cap deferred batch-write size. Each chunk processes
    at most that many files, flushes deferred writes, then moves on to the next
    chunk. Invariant data (heads and calibrations) is held across all chunks since
    it is small.

    Args:
        db: Database instance for persistence operations
        paths: List of absolute paths to tagged audio files
        models_dir: Path to ML models directory
        namespace: Tag namespace (e.g., "nom")
        version_tag_key: Metadata key for version tracking
        calibrate_heads: Whether to apply calibration heads
        on_progress: Optional callback invoked after each file
        max_write_workers: Max concurrent per-file calibration compute workers (default 4)
        prefetch_chunk_size: Maximum files processed per chunk before deferred
            writes flush (default 1000). Lower values reduce peak RAM and batch
            write size at the cost of more flush cycles.
        stop_event: When set, files not yet started are skipped, the current
            chunk's finished work is flushed, and the result says ``cancelled``.

    Returns:
        ApplyCalibrationResult with processed/failed/total counts. Its message
        includes the failed count and retry eligibility.

    """
    total = len(paths)
    if not paths:
        return ApplyCalibrationResult(
            processed=0,
            failed=0,
            total=0,
            message="No tagged files found. Run tagging first.",
        )

    logger.info(f"Writing calibrated tags to {total} files...")

    # --- Pre-compute small invariants once (cheap, shared across all chunks) ---
    _t0 = internal_ms()
    logger.info("[apply_calibration] Pre-computing batch context...")
    heads = discover_heads(models_dir, db)
    calibrations = load_calibration_lookup(db)
    calibration_version = get_calibration_version(db)
    head_thresholds = load_head_thresholds(db)

    _t_setup = (internal_ms().value - _t0.value) / 1000
    n_chunks = math.ceil(total / prefetch_chunk_size)
    logger.info(
        f"[apply_calibration] Setup complete in {_t_setup:.2f}s — "
        f"{total} files in {n_chunks} chunk(s) of {prefetch_chunk_size}"
    )

    def _process_file(file_path: str, ctx: BatchContext) -> bool | None:
        """Process a single file (runs in thread pool); ``None`` when skipped because of a stop."""
        if stop_event is not None and stop_event.is_set():
            return None
        try:
            params = WriteCalibratedTagsParams(
                file_path=file_path,
                models_dir=models_dir,
                namespace=namespace,
                version_tag_key=version_tag_key,
                calibrate_heads=calibrate_heads,
            )
            return write_calibrated_tags_wf(db=db, params=params, batch_ctx=ctx)
        except Exception as e:
            logger.warning(f"Failed to write calibrated tags for {file_path}: {e}", exc_info=True)
            return False

    # --- Chunk loop: process → flush ---
    success_count = 0
    fail_count = 0
    completed_count = 0

    _t_io_total = 0.0

    # Use ThreadPoolExecutor for concurrency control (replaces asyncio.Semaphore).
    # max_workers limits concurrent file processing, matching the previous semaphore behavior.
    with ThreadPoolExecutor(max_workers=max_write_workers) as executor:
        for chunk_start in range(0, total, prefetch_chunk_size):
            if stop_event is not None and stop_event.is_set():
                break
            chunk_paths = paths[chunk_start : chunk_start + prefetch_chunk_size]
            chunk_num = chunk_start // prefetch_chunk_size + 1
            chunk_size = len(chunk_paths)

            logger.info(
                f"[apply_calibration] Chunk {chunk_num}/{n_chunks}: processing {chunk_size} files "
                f"(chunk limit={prefetch_chunk_size})..."
            )

            batch_ctx = BatchContext(
                heads=heads,
                calibrations=calibrations,
                calibration_version=calibration_version,
                head_thresholds=head_thresholds,
            )

            _t_io_start = internal_ms()
            futures = [executor.submit(_process_file, fp, batch_ctx) for fp in chunk_paths]
            results: list[bool | BaseException | None] = []
            for f in futures:
                try:
                    results.append(f.result())
                except Exception as e:
                    results.append(e)

            for file_path, result in zip(chunk_paths, results, strict=False):
                if result is None:
                    continue  # skipped: the job is stopping
                if isinstance(result, BaseException):
                    logger.warning(f"Failed to write calibrated tags for {file_path}: {result}")
                    fail_count += 1
                elif result:
                    success_count += 1
                else:
                    fail_count += 1
                completed_count += 1
                if on_progress is not None:
                    on_progress(
                        completed_files=completed_count,
                        total_files=total,
                        current_file=file_path,
                    )

            _t_io_chunk = (internal_ms().value - _t_io_start.value) / 1000
            _t_io_total += _t_io_chunk

            # Persist DB updates before marking files stale for file write-back; only songs whose
            # generated tags or marker changed are marked.
            # The tag owner publishes mood assignments, head scores and the calibration marker
            # in one transaction (songs gone from the library are skipped and reported); the separate locator-addressed
            # hash/state update runs only after that publication succeeds. Any
            # failure leaves the file eligible for a later retry and avoids
            # projecting a partial DB update.
            writes_succeeded = True
            mood_commands = batch_ctx.pending_mood_commands
            changed_songs: tuple[SongIdentity, ...] = ()
            if mood_commands:
                logger.debug(
                    f"[apply_calibration] Chunk {chunk_num}/{n_chunks}: "
                    f"flushing {len(mood_commands)} mood replacement commands..."
                )
                mood_status: str | None = None
                try:
                    mood_result = db.library.tags.replace_mood_tags_batch(mood_commands)
                    mood_status = mood_result.status
                    changed_songs = mood_result.changed_songs
                except Exception:
                    mood_status = None
                    logger.warning("[apply_calibration] Batch mood flush raised unexpectedly", exc_info=True)
                else:
                    if mood_result.missing_songs and mood_status in ("UPDATED", "UNCHANGED"):
                        # The rest of the chunk is published; songs no longer in the library are reported.
                        missing_songs = set(mood_result.missing_songs)
                        logger.error(
                            "[apply_calibration] %d song(s) no longer in the library were not calibrated: %s",
                            len(missing_songs),
                            ", ".join(sorted(song.normalized_path for song in missing_songs)[:20]),
                        )
                        success_count -= len(missing_songs)
                        fail_count += len(missing_songs)
                        mood_commands = [command for command in mood_commands if command.song not in missing_songs]
                        batch_ctx.pending_calibration_hashes[:] = [
                            entry for entry in batch_ctx.pending_calibration_hashes if entry[0] not in missing_songs
                        ]

                if mood_status in ("UPDATED", "UNCHANGED") and changed_songs:
                    # The moods are published: their files are stale now, whatever happens to the
                    # hash flush below. Marked here, because a retry sees these moods as unchanged
                    # and would never mark them.
                    memberships = db.app.song_state_memberships(list(changed_songs))
                    stale = [song for song in changed_songs if STATE_TAGS_CURRENT in memberships.get(song, set())]
                    if stale:
                        transition_song_state(db, stale, STATE_TAGS_CURRENT, STATE_TAGS_NOT_FRESH)
                if mood_status not in ("UPDATED", "UNCHANGED"):
                    writes_succeeded = False
                    failed_writes = len(mood_commands)
                    success_count -= failed_writes
                    fail_count += failed_writes
                    if mood_status is not None:
                        logger.warning(
                            "[apply_calibration] Batch mood flush did not publish (%s)",
                            mood_status,
                        )

            if writes_succeeded and batch_ctx.pending_calibration_hashes:
                logger.debug(
                    f"[apply_calibration] Chunk {chunk_num}/{n_chunks}: "
                    f"flushing {len(batch_ctx.pending_calibration_hashes)} calibration hash updates..."
                )
                try:
                    update_file_calibration_hashes_batch(db, batch_ctx.pending_calibration_hashes)
                except Exception as e:
                    writes_succeeded = False
                    failed_writes = len(batch_ctx.pending_calibration_hashes)
                    success_count -= failed_writes
                    fail_count += failed_writes
                    logger.warning(f"[apply_calibration] Batch calibration hash flush failed: {e}", exc_info=True)

            logger.debug(f"[apply_calibration] Chunk {chunk_num}/{n_chunks} done in {_t_io_chunk:.2f}s I/O")

    _t_total = (internal_ms().value - _t0.value) / 1000
    logger.info(
        f"[apply_calibration] DONE in {_t_total:.2f}s — "
        f"setup={_t_setup:.2f}s io={_t_io_total:.2f}s | "
        f"{success_count}/{total} ok, {fail_count} failed"
    )
    logger.info(f"Applied calibration to DB: {success_count}/{total} files ({fail_count} failed)")

    cancelled = stop_event is not None and stop_event.is_set()
    return ApplyCalibrationResult(
        processed=success_count,
        failed=fail_count,
        total=total,
        message=(
            f"Wrote calibrated tags to {success_count}/{total} files ({fail_count} failed; eligible for retry)"
            + ("; stopped before the rest" if cancelled else "")
        ),
        cancelled=cancelled,
    )
