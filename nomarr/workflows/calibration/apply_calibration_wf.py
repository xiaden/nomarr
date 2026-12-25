"""Decide the moods of analysed songs again from their stored scores, without audio or models.

Database only: the tag-write job puts changed tags into the files.
"""

from __future__ import annotations

import logging
import math
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING, Protocol, cast

from nomarr.components.library.library_records_comp import find_library_containing_path
from nomarr.components.library.library_song_query_comp import _library_identity, _song_identity, get_library_song
from nomarr.components.ml.calibration.ml_calibration_state_comp import load_head_thresholds
from nomarr.components.ml.inference.ml_output_stream_store_comp import (
    build_output_stream_lookup,
    load_output_streams_for_song,
)
from nomarr.components.ml.onnx.ml_discovery_comp import discover_heads
from nomarr.components.tagging.mood_publication_comp import publish_song_moods
from nomarr.components.tagging.tagging_reconstruction_comp import decide_song_moods
from nomarr.helpers.dataclasses.song_tag_dataclass import MoodReplacementCommand
from nomarr.helpers.dto.recalibration_dto import ApplyCalibrationResult
from nomarr.helpers.time_helper import internal_ms

if TYPE_CHECKING:
    import threading

    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.helpers.dto.ml_head_dto import HeadInfo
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


def _song_for_path(db: Database, file_path: str) -> SongIdentity:
    """Resolve a physical library path to its natural locator."""
    library = find_library_containing_path(db, file_path)
    if library is None:
        raise FileNotFoundError(f"File not found in a configured library: {file_path}")
    song = get_library_song(db, file_path, library=library)
    if song is None:
        raise FileNotFoundError(f"File not found in the library database: {file_path}")
    return _song_identity(song, _library_identity(library))


def apply_calibration_wf(
    *,
    db: Database,
    paths: list[str],
    models_dir: str,
    on_progress: ApplyProgressCallback | None = None,
    max_write_workers: int = 4,
    prefetch_chunk_size: int = 1000,
    stop_event: threading.Event | None = None,
) -> ApplyCalibrationResult:
    """Give every song in *paths* the moods its stored scores mean now.

    Songs are decided in parallel and stored chunk by chunk, which bounds the memory used and
    the size of one write. A song that fails stays not calibrated and is counted as failed.

    Args:
        db: Database instance for persistence operations
        paths: List of absolute paths of analysed songs
        models_dir: Path to ML models directory
        on_progress: Optional callback invoked after each file
        max_write_workers: Songs decided at once
        prefetch_chunk_size: Songs decided before their moods are stored
        stop_event: When set, files not yet started are skipped, the current
            chunk's finished work is stored, and the result says ``cancelled``.

    """
    total = len(paths)
    if not paths:
        return ApplyCalibrationResult(processed=0, failed=0, total=0, message="No song waits for new moods.")

    started = internal_ms().value
    heads = cast("list[HeadInfo]", discover_heads(models_dir, db))
    if not heads:
        msg = f"No heads discovered in {models_dir}"
        raise ValueError(msg)
    lookup = build_output_stream_lookup(db, heads)
    version = db.app.get_calibration_version()
    if version is None:
        raise RuntimeError("The calibration version is stored when the models are registered, and is missing")
    head_thresholds = load_head_thresholds(db)

    def decide(file_path: str) -> MoodReplacementCommand | None:
        song = _song_for_path(db, file_path)
        streams = load_output_streams_for_song(db, song, file_path, heads, output_lookup=lookup)
        if not streams:
            return None  # logged there; the song is analysed again
        moods = decide_song_moods(streams, heads, head_thresholds)
        return MoodReplacementCommand(song, moods.assignments, version, moods.head_scores)

    def decide_or_none(file_path: str) -> tuple[bool, MoodReplacementCommand | None]:
        """``(tried, command)`` for one song (runs in the thread pool)."""
        if stop_event is not None and stop_event.is_set():
            return False, None
        try:
            return True, decide(file_path)
        except Exception as e:
            logger.warning("[apply_calibration] Could not decide the moods of %s: %s", file_path, e, exc_info=True)
            return True, None

    n_chunks = math.ceil(total / prefetch_chunk_size)
    logger.info("[apply_calibration] %d songs in %d chunk(s) of %d", total, n_chunks, prefetch_chunk_size)
    success_count = 0
    completed_count = 0
    with ThreadPoolExecutor(max_workers=max_write_workers) as executor:
        for chunk_start in range(0, total, prefetch_chunk_size):
            if stop_event is not None and stop_event.is_set():
                break
            chunk = paths[chunk_start : chunk_start + prefetch_chunk_size]
            commands: list[MoodReplacementCommand] = []
            for file_path, (tried, command) in zip(chunk, executor.map(decide_or_none, chunk), strict=True):
                if not tried:
                    continue
                if command is not None:
                    commands.append(command)
                completed_count += 1
                if on_progress is not None:
                    on_progress(completed_files=completed_count, total_files=total, current_file=file_path)
            try:
                success_count += len(publish_song_moods(db, commands))
            except Exception:
                logger.warning("[apply_calibration] Storing the moods of a chunk failed", exc_info=True)

    fail_count = completed_count - success_count
    logger.info(
        "[apply_calibration] %d of %d songs have new moods, %d failed, %.1f s",
        success_count,
        total,
        fail_count,
        (internal_ms().value - started) / 1000,
    )
    cancelled = stop_event is not None and stop_event.is_set()
    return ApplyCalibrationResult(
        processed=success_count,
        failed=fail_count,
        total=total,
        message=f"{success_count} of {total} songs have new moods" + ("; stopped before the rest" if cancelled else ""),
        cancelled=cancelled,
    )
