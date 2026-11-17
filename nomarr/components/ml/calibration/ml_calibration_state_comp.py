"""Persistence wrappers for calibration state management.

Absorbs all calibration-related ``db.*`` calls from calibration workflows
so they never touch persistence directly.
"""

from __future__ import annotations

import logging
from dataclasses import replace
from typing import TYPE_CHECKING, Any

from nomarr.components.library.library_records_comp import list_library_records
from nomarr.components.library.library_song_state_comp import (
    bulk_set_not_calibrated,
    bulk_set_not_vectors_extracted,
    get_calibration_status_by_library,
    transition_song_state,
)
from nomarr.components.ml.calibration.ml_calibration_comp import compute_global_calibration_hash
from nomarr.components.ml.segmentation.ml_section_settings_comp import load_section_thresholds
from nomarr.helpers.constants.file_states import STATE_CALIBRATED, STATE_NOT_CALIBRATED
from nomarr.helpers.dataclasses.calibration_history_dataclass import CalibrationHistorySnapshot
from nomarr.helpers.dataclasses.calibration_state_dataclass import CalibrationState
from nomarr.helpers.dataclasses.head_thresholds_dataclass import HeadThresholds
from nomarr.helpers.time_helper import now_ms

if TYPE_CHECKING:
    from collections.abc import Mapping

    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)


def count_recent_calibration_states(db: Database, threshold: int) -> int:
    """Count calibration state records updated at or after ``threshold``."""
    states = db.ml.list_calibration_states()
    return sum(1 for state in states if state.updated_at is not None and state.updated_at >= threshold)


def get_latest_calibration_state_updated_at(db: Database) -> int | None:
    """Return the most recent non-null ``updated_at`` timestamp."""
    states = db.ml.list_calibration_states()
    timestamps = [state.updated_at for state in states if state.updated_at is not None]
    return max(timestamps) if timestamps else None


def load_calibration_state(
    db: Database,
    model_id: str,
    head_name: str,
    label: str,
) -> CalibrationState | None:
    """Load one calibration state by its logical (model, head, label) identity."""
    return db.ml.get_calibration_state_view(model_id, head_name, label)


# ---------------------------------------------------------------------------
# Calibration state CRUD
# ---------------------------------------------------------------------------


def save_calibration_state(
    db: Database,
    *,
    model_id: str,
    head_name: str,
    label: str,
    calibration_def_hash: str,
    histogram_spec: dict[str, Any],
    p5: float,
    p95: float,
    sample_count: int,
    underflow_count: int,
    overflow_count: int,
    histogram_bins: list[dict[str, Any]] | None = None,
) -> None:
    """Persist a single label's calibration state (upsert).

    Args:
        db: Database instance
        model_id: Stable model identity
        head_name: Head name (e.g., "mood_happy")
        label: Label to calibrate (e.g., "happy")
        calibration_def_hash: MD5 hash of calibration definition
        histogram_spec: Histogram parameters {lo, hi, bins, bin_width}
        p5: 5th percentile value
        p95: 95th percentile value
        sample_count: Total samples in histogram
        underflow_count: Samples below lo
        overflow_count: Samples above hi
        histogram_bins: Sparse histogram bins

    """
    state = CalibrationState(
        model_id=model_id,
        head_name=head_name,
        label=label,
        calibration_def_hash=calibration_def_hash,
        histogram=histogram_spec,
        histogram_bins=histogram_bins,
        p5=p5,
        p95=p95,
        sample_count=sample_count,
        underflow_count=underflow_count,
        overflow_count=overflow_count,
        updated_at=now_ms().value,
    )
    db.ml.replace_calibration_state(state)


def load_all_calibration_states(
    db: Database,
) -> list[CalibrationState]:
    """Return every calibration state as a domain value."""
    return [state for state, _model in db.ml.list_calibration_states_with_models()]


CalibrationKey = tuple[str, str]
"""``(head_name, label)``: a label name is only unique within its head."""


def load_calibration_lookup(db: Database) -> dict[CalibrationKey, dict[str, Any]]:
    """Return calibration parameters keyed by ``(head_name, label)`` for reconstruction."""
    calibration_states = load_all_calibration_states(db)
    if not calibration_states:
        logger.debug("[calibration_state] No calibrations in database (initial state)")
        return {}

    calibrations: dict[CalibrationKey, dict[str, Any]] = {}
    for state in calibration_states:
        label = state.label
        p5 = state.p5
        p95 = state.p95
        calibration_def_hash = state.calibration_def_hash
        if label and p5 is not None and p95 is not None:
            calibrations[(str(state.head_name), str(label))] = {
                "p5": p5,
                "p95": p95,
                "calibration_def_hash": calibration_def_hash,
            }

    logger.debug("[calibration_state] Loaded %d calibrations from database", len(calibrations))
    return calibrations


def rename_calibration_labels(db: Database, model_id: str, head_name: str, renames: Mapping[str, str]) -> int:
    """Move one head's calibration states and history from old label names to new ones.

    ``renames`` maps old -> new and may swap names ("Relaxed" <-> "Not relaxed"): every
    affected row is read first, then removed, then written back under its new name, so a
    swap never overwrites the other side. Percentiles, histograms and snapshot times are
    kept: they belong to the output, not to its name. Returns the states moved.
    """
    states = [s for s in db.ml.list_calibration_states() if s.model_id == model_id and s.head_name == head_name]
    moving = [s for s in states if s.label in renames]
    history = {old: db.ml.list_calibration_history(model_id, head_name, old) for old in renames}
    for state in moving:
        db.ml.remove_calibration_state(state)
    for old in renames:
        db.ml.remove_calibration_history(model_id, head_name, old, keep_count=0)
    for state in moving:
        db.ml.replace_calibration_state(replace(state, label=renames[state.label]))
    for old, snapshots in history.items():
        for snapshot in snapshots:
            db.ml.add_calibration_history(replace(snapshot, label=renames[old]))
    return len(moving)


def delete_calibration_state(
    db: Database,
    model_id: str,
    head_name: str,
    label: str,
) -> None:
    """Delete one calibration state record."""
    calibration_doc = load_calibration_state(db, model_id, head_name, label)
    if calibration_doc is None:
        return

    db.ml.remove_calibration_state(calibration_doc)


def create_calibration_history_snapshot(
    db: Database,
    model_id: str,
    head_name: str,
    label: str,
    p5: float,
    p95: float,
    sample_count: int,
    underflow_count: int,
    overflow_count: int,
    p5_delta: float | None = None,
    p95_delta: float | None = None,
    n_delta: int | None = None,
) -> None:
    """Record one calibration history snapshot for a model/head/label identity."""
    snapshot = CalibrationHistorySnapshot(
        model_id=model_id,
        head_name=head_name,
        label=label,
        snapshot_at=now_ms().value,
        p5=p5,
        p95=p95,
        sample_count=sample_count,
        underflow_count=underflow_count,
        overflow_count=overflow_count,
        p5_delta=p5_delta,
        p95_delta=p95_delta,
        n_delta=n_delta,
    )
    db.ml.add_calibration_history(snapshot)


def get_latest_calibration_history_snapshot(
    db: Database,
    model_id: str,
    head_name: str,
    label: str,
) -> CalibrationHistorySnapshot | None:
    """Return the newest history snapshot for one model/head/label identity."""
    return db.ml.get_latest_calibration_history_snapshot(model_id, head_name, label)


def delete_old_calibration_history_snapshots(
    db: Database,
    model_id: str,
    head_name: str,
    label: str,
    keep_count: int = 100,
) -> int:
    """Delete old history snapshots, retaining the newest ``keep_count`` rows.

    Delegates to the repository's natural-identity retention intent, which
    removes everything beyond the newest ``keep_count`` snapshots for the
    identity and returns the number of rows removed.
    """
    return db.ml.remove_calibration_history(model_id, head_name, label, keep_count)


# ---------------------------------------------------------------------------
# Calibration bookkeeping
# ---------------------------------------------------------------------------


def get_calibration_version(db: Database) -> str | None:
    """Return the current global calibration version hash, or ``None``."""
    return db.app.get_calibration_version()


def set_calibration_version(db: Database, version_hash: str) -> None:
    """Set the global calibration version hash."""
    db.app.set_calibration_version(version_hash)


# Bump when the head-share computation (ml_head_share_comp) changes what it stores.
SHARES_FORMAT = 2  # 2: the tonal share was dropped with the tonal_atonal head


def current_calibration_version(db: Database) -> str:
    """The version a song's calibrated tags must carry to be current.

    Covers every calibration state (``compute_global_calibration_hash``) and the inputs
    of the head shares that calibration apply also writes: the per-backbone section
    thresholds and ``SHARES_FORMAT``. Changing any of them makes every song's tags stale.
    """
    import hashlib

    base = compute_global_calibration_hash(load_all_calibration_states(db))
    sections = ",".join(f"{backbone}={value:.4f}" for backbone, value in sorted(load_section_thresholds(db).items()))
    return hashlib.md5(f"{base}|shares={SHARES_FORMAT}|sections={sections}".encode()).hexdigest()


def refresh_calibration_version(db: Database) -> int | None:
    """Store the current version; when it changed, send calibrated songs back for re-apply.

    Returns the songs re-queued, or ``None`` when nothing changed (or the library has
    never been calibrated, so there is nothing to bring up to date).
    """
    stored = get_calibration_version(db)
    if stored is None:
        return None
    current = current_calibration_version(db)
    if current == stored:
        return None
    set_calibration_version(db, current)
    return bulk_set_not_calibrated(db)


def get_calibration_last_run(db: Database) -> int | None:
    """Return the timestamp (ms) of the last calibration run, or ``None``."""
    return db.app.get_calibration_last_run()


def set_calibration_last_run(db: Database, timestamp: str) -> None:
    """Record the timestamp of the last calibration run."""
    db.app.set_calibration_last_run(timestamp)


# ---------------------------------------------------------------------------
# Library-file queries related to calibration
# ---------------------------------------------------------------------------


def update_file_calibration_hash(
    db: Database,
    song: SongIdentity,
    calibration_hash: str,
) -> bool:
    """Persist a hash and mark one located song calibrated."""
    updated = db.library.update_song_calibration_hash(song, calibration_hash)
    if not updated:
        return False
    transition_song_state(db, [song], STATE_NOT_CALIBRATED, STATE_CALIBRATED)
    return True


def update_file_calibration_hashes_batch(
    db: Database,
    updates: list[tuple[SongIdentity, str]],
) -> int:
    """Mark multiple naturally addressed songs as calibrated after updating hashes."""
    if not updates:
        return 0
    updated = db.library.update_song_calibration_hashes(updates)
    if updated:
        transition_song_state(db, [song for song, _ in updates], STATE_NOT_CALIBRATED, STATE_CALIBRATED)
    return updated


def compute_reconciliation_info(
    db: Database,
    global_version: str | None,
) -> dict[str, Any]:
    """Compute which libraries need reconciliation after calibration.

    Checks all libraries with ``file_write_mode`` in ``('minimal', 'full')``
    and counts files with outdated ``calibration_hash``.

    Returns:
        ``{"requires_reconciliation": bool,
          "affected_libraries": [{library_id, name, outdated_files, file_write_mode}]}``

    """
    if not global_version:
        return {"requires_reconciliation": False, "affected_libraries": []}

    # Get libraries with write modes that use mood tags
    all_libraries = list_library_records(db, include_scan=False)
    writable_libraries = {lib.id: lib for lib in all_libraries if lib.file_write_mode in ("minimal", "full")}

    if not writable_libraries:
        return {"requires_reconciliation": False, "affected_libraries": []}

    # Get calibration status by library
    calibration_status = get_calibration_status_by_library(db)

    affected_libraries = []
    for status in calibration_status:
        library_id = status["library_id"]
        if library_id in writable_libraries and status["not_calibrated_count"] > 0:
            lib = writable_libraries[library_id]
            affected_libraries.append(
                {
                    "library_id": library_id,
                    "name": lib.name or "Unknown",
                    "outdated_files": status["not_calibrated_count"],
                    "file_write_mode": lib.file_write_mode,
                }
            )

    return {
        "requires_reconciliation": len(affected_libraries) > 0,
        "affected_libraries": affected_libraries,
    }


def clear_all_calibration_data(db: Database) -> dict[str, int]:
    """Remove all calibration data from the database.

    Truncates the calibration_state and calibration_history tables,
    clears the calibration bookkeeping values, and transitions all library
    files to the not calibrated and not vectors extracted states.

    Args:
        db: Database instance

    Returns:
        Summary containing ``files_updated`` and ``bookkeeping_values_cleared``.

    """
    # Multi-domain thin sanctioned sequence (ADR-046): the destructive ML table
    # resets live under maintenance, app bookkeeping on the app facade, and the
    # library state transitions via components. Each call is one atomic intent;
    # no single ML operation replaces this because it spans three sub-facades.
    db.ml.maintenance.truncate_calibration_states()
    db.ml.maintenance.truncate_calibration_history()

    # Clear calibration bookkeeping atomically (returns the number removed)
    bookkeeping_values_cleared = db.app.clear_calibration_metadata()

    # Mark all files as not calibrated and not vectors extracted
    files_updated = bulk_set_not_calibrated(db)
    bulk_set_not_vectors_extracted(db)

    return {"files_updated": files_updated, "bookkeeping_values_cleared": bookkeeping_values_cleared}


def load_head_thresholds(db: Database) -> dict[str, HeadThresholds]:
    """Per-head tier threshold overrides keyed by head name (heads absent use the defaults)."""
    stored = db.app.get_head_thresholds()
    result: dict[str, HeadThresholds] = {}
    for head_name, values in stored.items():
        try:
            result[head_name] = HeadThresholds.from_dict(values)
        except (TypeError, ValueError):
            logger.warning("[calibration] Ignoring invalid stored thresholds for head %s", head_name)
    return result


def save_head_thresholds(db: Database, head_name: str, thresholds: HeadThresholds | None) -> None:
    """Store one head's thresholds, or drop its override when ``thresholds`` is None."""
    stored = db.app.get_head_thresholds()
    if thresholds is None:
        stored.pop(head_name, None)
    else:
        stored[head_name] = thresholds.to_dict()
    db.app.set_head_thresholds(stored)
