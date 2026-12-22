"""Calibration generation workflow.

This workflow generates calibrations for all model heads with drift tracking:
- Queries library tags to compute min/max calibrations
- Calculates drift metrics by comparing to reference calibrations
- Stores calibration history in database
- Saves versioned calibration sidecar files
- Updates reference calibration files for unstable heads

ARCHITECTURE:
- This is a PURE WORKFLOW that orchestrates: ML calibration, DB tracking, file I/O
- It does NOT import services, interfaces, or the application object
- Callers must provide all dependencies: db, models_dir, namespace, thresholds

EXPECTED DEPENDENCIES:
- `db: Database` - Database instance with calibration and library accessors
- `models_dir: str` - Path to models directory (for saving/loading calibrations)
- `namespace: str` - Tag namespace (e.g., "nom")
- `thresholds: dict[str, float] | None` - Custom drift thresholds

USAGE:
    from nomarr.workflows.calibration.generate_calibration_wf import generate_calibration_workflow

    result = generate_calibration_workflow(
        db=database_instance,
        models_dir="/app/models",
        namespace="nom",
        thresholds={"apd_p5": 0.01, "srd": 0.05, ...}
    )
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from nomarr.components.library.library_song_state_comp import bulk_set_not_calibrated
from nomarr.components.ml.calibration.ml_calibration_comp import (
    compute_calibration_def_hash,
    generate_calibration_from_histogram,
)
from nomarr.components.ml.calibration.ml_calibration_state_comp import (
    current_calibration_version,
    get_calibration_version,
    save_calibration_state,
    set_calibration_last_run,
    set_calibration_version,
)
from nomarr.components.ml.onnx.ml_discovery_comp import discover_heads
from nomarr.components.tagging.mood_labels_comp import normalize_tag_label

if TYPE_CHECKING:
    import threading
    from collections.abc import Callable

    from nomarr.persistence.db import Database


logger = logging.getLogger(__name__)


# ----------------------------------------------------------------------
# Workflow-Internal Helper DTOs
# ----------------------------------------------------------------------


@dataclass
class ParseTagKeyResult:
    """Result from _parse_tag_key() private helper (workflow-internal)."""

    model_name: str
    head_name: str
    label: str


# ----------------------------------------------------------------------
# Drift Metrics Functions (Internal to Calibration Workflow)
# ----------------------------------------------------------------------


# =============================================================================
# Histogram-Based Calibration Workflow
# =============================================================================


def generate_histogram_calibration_wf(
    db: Database,
    models_dir: str,
    progress_callback: Callable[..., None] | None = None,
    stop_event: threading.Event | None = None,
) -> dict[str, Any]:
    """Generate histogram-based calibrations for all model labels (single pass).

    Per-label semantics: Iterates over heads, then for each head iterates over
    its labels, generating independent calibrations. Binary classification heads
    (e.g., gender) produce 2 calibration documents (male, female), each with
    independent P5/P95 ranges. Regression heads produce 1 calibration per label.
    Total: 22 calibration_state documents across 12 heads.

    Stateless, idempotent workflow. Always computes from current DB state.
    Uses sparse uniform histogram (10,000 bins) to derive p5/p95 percentiles.

    Args:
        db: Database instance
        models_dir: Path to models directory
        progress_callback: Optional callback for progress updates (per-head granularity)
        stop_event: When set, no further head is started; heads already saved
            stay and the result says ``cancelled``.

    Returns:
        {
          "version": int,
          "heads_processed": int,
          "heads_success": int,
          "heads_failed": int,
          "results": {label_key: {p5, p95, n, underflow_count, overflow_count}},
          "global_version": str
        }

    Note:
        results keys are "model:head:label" format (e.g., "effnet-20220825:gender:male").

    """
    logger.info("[histogram_calibration_wf] Starting histogram-based calibration generation")

    # Discover all heads
    heads = discover_heads(models_dir, db)
    if not heads:
        logger.warning("[histogram_calibration_wf] No heads found in models directory")
        return {"version": 0, "heads_processed": 0, "heads_success": 0, "heads_failed": 0, "results": {}}

    logger.info(f"[histogram_calibration_wf] Discovered {len(heads)} heads")

    results = {}
    success_count = 0
    failed_count = 0
    total_heads = len(heads)

    cancelled = False
    for head_idx, head_info in enumerate(heads):
        if stop_event is not None and stop_event.is_set():
            # Heads already saved stay; the version below still reflects them.
            cancelled = True
            logger.info("[histogram_calibration_wf] Stopped after %d of %d heads", head_idx, total_heads)
            break
        # Resolve model_id from head's model_path
        model_doc = db.ml.get_model_by_path(head_info.model_path)
        if model_doc is None:
            logger.error(f"[histogram_calibration_wf] No model found for path: {head_info.model_path}")
            failed_count += 1
            continue

        model_id = model_doc.id
        head_name = head_info.name
        labels = head_info.labels

        logger.info(f"[histogram_calibration_wf] Processing head {head_name} (model_id={model_id}, labels={labels})")

        # Report progress (per-head, outer loop)
        if progress_callback:
            progress_callback(
                current_head=head_name,
                current_head_index=head_idx + 1,
                total_heads=total_heads,
            )

        # Iterate over labels (per-label calibration)
        for output_index, raw_label in enumerate(labels):
            # Normalize label to match DB tag format ("non_party" → "not_party")
            label = normalize_tag_label(raw_label)
            label_key = f"{model_id}:{head_name}:{label}"
            logger.info(f"[histogram_calibration_wf] Processing label {label_key}")

            try:
                # Generate calibration from histogram (single label)
                calib_result = generate_calibration_from_histogram(
                    db=db,
                    model_id=model_id,
                    head_name=head_name,
                    label=label,
                    lo=0.0,
                    hi=1.0,
                    bins=10000,
                    output_index=output_index,
                )

                # Compute calibration definition hash (includes label)
                calib_def_hash = compute_calibration_def_hash(model_id, head_name, label)

                # Upsert calibration_state (includes label)
                save_calibration_state(
                    db,
                    model_id=model_id,
                    head_name=head_name,
                    label=label,
                    calibration_def_hash=calib_def_hash,
                    histogram_spec={"lo": 0.0, "hi": 1.0, "bins": 10000, "bin_width": 0.0001},
                    p5=calib_result["p5"],
                    p95=calib_result["p95"],
                    sample_count=calib_result["n"],
                    underflow_count=calib_result["underflow_count"],
                    overflow_count=calib_result["overflow_count"],
                    histogram_bins=calib_result.get("histogram_bins"),
                )

                results[label_key] = calib_result
                success_count += 1

                logger.debug(
                    f"[histogram_calibration_wf] {label_key}: p5={calib_result['p5']:.4f}, "
                    f"p95={calib_result['p95']:.4f}, n={calib_result['n']}",
                )

            except Exception as e:
                logger.exception(f"[histogram_calibration_wf] Failed to generate calibration for {label_key}: {e}")
                failed_count += 1

    logger.info(f"[histogram_calibration_wf] Completed: {success_count} success, {failed_count} failed")

    # Compute and store global calibration version
    global_version_hash = current_calibration_version(db)
    current_timestamp = str(int(__import__("time").time() * 1000))

    previous_version = get_calibration_version(db)
    set_calibration_version(db, global_version_hash)
    set_calibration_last_run(db, current_timestamp)

    # A changed calibration must reach songs calibrated under the old one: they go
    # back to not_calibrated so the next apply re-decides their moods from the
    # stored head streams, with no rescan.
    if previous_version != global_version_hash:
        requeued = bulk_set_not_calibrated(db)
        logger.info(f"[histogram_calibration_wf] Calibration changed; {requeued} songs queued for re-apply")

    logger.info(f"[histogram_calibration_wf] Stored global calibration version: {global_version_hash[:12]}...")

    return {
        "version": 1,
        "heads_processed": len(heads),
        "heads_success": success_count,
        "heads_failed": failed_count,
        "results": results,
        "global_version": global_version_hash,
        "cancelled": cancelled,
    }
