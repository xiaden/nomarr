"""CalibrationFacade - Thin orchestration wrapper for calibration generation workflow.

This service delegates to workflows.calibration_generation for the actual calibration logic.
It provides dependency injection (db, models_dir, namespace, thresholds) from the application
context to the pure workflow function.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, TypedDict
from typing import cast as type_cast

from nomarr.components.library.library_song_state_comp import bulk_set_not_calibrated
from nomarr.components.ml.calibration.ml_calibration_state_comp import (
    clear_all_calibration_data,
    load_all_calibration_states,
    load_head_thresholds,
    save_head_thresholds,
)
from nomarr.components.ml.onnx.ml_discovery_comp import discover_heads
from nomarr.helpers.dataclasses.head_thresholds_dataclass import DEFAULT_HEAD_THRESHOLDS, HeadThresholds

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.calibration_state_dataclass import CalibrationState
    from nomarr.persistence.db import Database
    from nomarr.services.pipeline_svc import LibraryPipelineService


logger = logging.getLogger(__name__)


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
