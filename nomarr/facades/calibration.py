"""CalibrationFacade - Thin orchestration wrapper for calibration generation workflow.

This service delegates to workflows.calibration_generation for the actual calibration logic.
It provides dependency injection (db, models_dir, namespace, thresholds) from the application
context to the pure workflow function.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, TypedDict
from typing import cast as type_cast

from nomarr.components.library.library_song_state_comp import bulk_set_not_calibrated
from nomarr.components.ml.calibration.ml_calibration_state_comp import (
    clear_all_calibration_data,
    load_all_calibration_states,
    load_calibration_state,
    load_head_thresholds,
    save_head_thresholds,
)
from nomarr.components.ml.onnx.ml_discovery_comp import discover_heads, discover_heads_no_db
from nomarr.helpers.dataclasses.head_thresholds_dataclass import DEFAULT_HEAD_THRESHOLDS, HeadThresholds
from nomarr.helpers.dto.calibration_dto import EnsureCalibrationsExistResult

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.calibration_state_dataclass import CalibrationState
    from nomarr.persistence.db import Database
    from nomarr.services.pipeline_svc import LibraryPipelineService


logger = logging.getLogger(__name__)


class HistogramGenerationStatusDict(TypedDict):
    """Background histogram-generation lifecycle snapshot."""

    running: bool
    completed: bool
    error: str | None
    result: dict[str, Any] | None


class HistogramGenerationProgressDict(TypedDict):
    """Background histogram-generation per-head progress snapshot."""

    current_head: str | None
    current_head_index: int | None
    total_heads: int
    completed_heads: int
    remaining_heads: int
    last_updated: int | None
    is_running: bool


class HistogramGenerationCombinedStatusDict(TypedDict):
    """Combined background histogram-generation lifecycle and progress snapshot."""

    running: bool
    completed: bool
    error: str | None
    result: dict[str, Any] | None
    current_head: str | None
    current_head_index: int | None
    total_heads: int
    completed_heads: int
    remaining_heads: int
    last_updated: int | None
    is_running: bool


@dataclass
class CalibrationConfig:
    """Configuration for CalibrationFacade."""

    models_dir: str
    namespace: str
    thresholds: dict[str, float] = field(default_factory=dict)


def check_missing_calibrations(models_dir: str) -> list[dict[str, str]]:
    """Check which heads are missing calibration files.

    Scans models directory to find all heads and checks if each has
    a calibration.json (or calibration-v*.json) file.

    Args:
        models_dir: Path to models directory

    Returns:
        List of dicts with missing calibration info:
            - model: Model name (e.g., "effnet")
            - head: Head name (e.g., "mood_happy")
            - path: Expected calibration file path

    Example:
        >>> check_missing_calibrations("/app/models")
        [
            {"model": "effnet", "head": "mood_happy", "path": "/app/models/effnet/heads/mood_happy-calibration.json"},
            ...
        ]

    """
    logger.info(f"[calibration_download] Scanning for heads in {models_dir}")

    # Discover all heads
    heads = discover_heads_no_db(models_dir)

    missing = []

    for head in heads:
        # Determine expected calibration file path
        model_path = head.model_path
        model_dir = os.path.dirname(model_path)
        model_base = os.path.basename(model_path).rsplit(".", 1)[0]

        # Check for calibration.json (reference file)
        calib_path = os.path.join(model_dir, f"{model_base}-calibration.json")

        if not os.path.exists(calib_path):
            # Also check for versioned files (calibration-v*.json)
            has_versioned = any(
                f.startswith(f"{model_base}-calibration-v") and f.endswith(".json") for f in os.listdir(model_dir)
            )

            if not has_versioned:
                missing.append(
                    {
                        "model": head.backbone,
                        "head": head.name,
                        "path": calib_path,
                    },
                )

    logger.info(f"[calibration_download] Found {len(missing)} heads without calibration files")

    return missing


def ensure_calibrations_exist(
    repo_url: str,
    models_dir: str,
    auto_download: bool = False,
) -> EnsureCalibrationsExistResult:
    """Ensure calibration files exist, optionally downloading if missing.

    This is the main entry point for calibration availability checking.
    Called during application startup to verify calibrations are available.

    Args:
        repo_url: GitHub repository URL for calibration files
        models_dir: Path to local models directory
        auto_download: If True, automatically download missing files (not yet implemented)

    Returns:
        EnsureCalibrationsExistResult DTO

    Example:
        >>> ensure_calibrations_exist("https://github.com/xiaden/nom-cal", "/app/models")
        EnsureCalibrationsExistResult(has_calibrations=False, missing_count=5, ...)

    """
    logger.info("[calibration_download] Checking calibration availability")

    missing = check_missing_calibrations(models_dir)

    if not missing:
        logger.info("[calibration_download] All heads have calibration bundle files")
        return EnsureCalibrationsExistResult(
            has_calibrations=True,
            missing_count=0,
            missing_heads=[],
            action_required=None,
        )

    logger.warning(f"[calibration_download] {len(missing)} heads missing calibration bundle files")

    if auto_download:
        logger.warning(
            "[calibration_download] Auto-download requested but unavailable — "
            "automatic calibration download is not implemented; continuing without download",
        )

    return EnsureCalibrationsExistResult(
        has_calibrations=False,
        missing_count=len(missing),
        missing_heads=missing,
        action_required=(
            f"Download calibration bundles from {repo_url} and import via "
            f"import_calibration_bundle_wf, or enable calibrate_heads mode in config"
        ),
    )


class CalibrationFacade:
    """Calibration domain API: histograms, states, and the generation job (run by the pipeline)."""

    def __init__(self, db: Database, cfg: CalibrationConfig, pipeline: LibraryPipelineService) -> None:
        self._db = db
        self.cfg = cfg
        self._pipeline = pipeline

    def start_histogram_calibration_background(self) -> bool:
        """Start histogram calibration generation. Returns False if already running."""
        return self._pipeline.start_calibration_generation()

    def is_generation_running(self) -> bool:
        return self._pipeline.is_calibration_generation_running()

    def get_generation_combined_status(self) -> HistogramGenerationCombinedStatusDict:
        """Lifecycle status and per-head progress of calibration generation."""
        return type_cast("HistogramGenerationCombinedStatusDict", self._pipeline.get_calibration_generation_status())

    # -------------------------------------------------------------------------
    #  Histogram-Based Calibration (Primary System)
    # -------------------------------------------------------------------------

    # -- Threading infrastructure (NOT domain logic; see .opencode/skills/nomarr-layers/references/services.md) --

    def get_histogram_for_head(self, model_key: str, head_name: str, label: str) -> dict[str, Any]:
        """Get stored histogram bins for a specific label.

        Args:
            model_key: Model identifier (e.g., "0123456789abcdef", a 16-hex
                RegisteredModel.id)
            head_name: Head name (e.g., "mood_happy")
            label: Label name (e.g., "happy", "male")

        Returns:
            {
              "model_key": str,
              "head_name": str,
              "label": str,
              "histogram_bins": [{val: float, count: int}, ...],
              "p5": float,
              "p95": float,
              "n": int,
              "histogram_spec": {lo, hi, bins, bin_width}
            }

        Raises:
            ValueError: If no calibration state found for label

        """
        state = load_calibration_state(self._db, model_key, head_name, label)
        if not state:
            raise ValueError(f"No calibration state found for {model_key}:{head_name}:{label}")

        return {
            "model_key": model_key,
            "head_name": head_name,
            "label": label,
            "histogram_bins": state.histogram_bins or [],
            "p5": state.p5,
            "p95": state.p95,
            "n": state.sample_count,
            "histogram_spec": state.histogram,
        }

    def get_all_calibration_states(self) -> list[CalibrationState]:
        """Get all calibration states with histogram bins.

        Returns:
            List of calibration state documents with histogram_bins

        """
        return load_all_calibration_states(self._db)

    # -------------------------------------------------------------------------

    def list_head_thresholds(self) -> list[dict[str, Any]]:
        """Every discovered head with its tier thresholds (its own, or the defaults)."""
        overrides = load_head_thresholds(self._db)
        heads = sorted(discover_heads(self.cfg.models_dir, self._db), key=lambda head: head.name)
        return [
            {
                "head": head.name,
                "backbone": head.backbone,
                "labels": list(head.labels),
                "thresholds": overrides.get(head.name, DEFAULT_HEAD_THRESHOLDS).to_dict(),
                "is_default": head.name not in overrides,
            }
            for head in heads
        ]

    def set_head_thresholds(self, head_name: str, values: dict[str, Any] | None) -> bool:
        """Store one head's thresholds (None resets it to the defaults) and re-apply.

        Songs go back to not_calibrated and apply re-decides their tiers from the
        stored head streams, so the change reaches every song without a rescan.
        Returns whether apply started.

        Raises:
            LookupError: ``head_name`` is not a discovered head.
            ValueError: the values are out of range or out of order.
            RuntimeError: calibration is being generated or applied right now.

        """
        if head_name not in {head.name for head in discover_heads(self.cfg.models_dir, self._db)}:
            msg = f"Unknown head: {head_name}"
            raise LookupError(msg)
        thresholds = HeadThresholds.from_dict(values) if values is not None else None
        if self.is_generation_running() or self._pipeline.is_calibration_apply_running():
            msg = "Calibration is running; try again when it finishes"
            raise RuntimeError(msg)
        save_head_thresholds(self._db, head_name, thresholds)
        bulk_set_not_calibrated(self._db)
        return self._pipeline.start_calibration_apply()

    def clear_calibration(self) -> dict[str, int]:
        """Clear all calibration data from the database.

        Removes ``db.ml`` calibration state/history, the calibration
        bookkeeping values (via ``db.app.clear_calibration_metadata()``),
        and transitions all library files to the not-calibrated and
        not-vectors-extracted states.

        Returns:
            Summary: {changed_songs, bookkeeping_values_cleared}

        Raises:
            RuntimeError: If calibration generation is currently running.

        """
        # Clearing under a running job would race its writes (#182).
        if self.is_generation_running() or self._pipeline.is_calibration_apply_running():
            msg = "Cannot clear calibration while calibration generation or apply is running."
            raise RuntimeError(msg)

        return clear_all_calibration_data(self._db)

    # -------------------------------------------------------------------------
    #  Reconciliation Info
