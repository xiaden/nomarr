"""Calibration for the interface: what Nomarr ships, and each head's own thresholds."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from nomarr.components.library.library_song_state_comp import bulk_set_not_calibrated
from nomarr.components.ml.calibration.ml_calibration_state_comp import load_head_thresholds, save_head_thresholds
from nomarr.components.ml.onnx.ml_discovery_comp import discover_heads
from nomarr.helpers.constants.calibration import (
    CALIBRATION_RELEASE,
    CALIBRATION_SONGS,
    SHIPPED_PERCENTILES,
    SHIPPED_SPREAD,
)
from nomarr.helpers.dataclasses.head_thresholds_dataclass import DEFAULT_HEAD_THRESHOLDS, HeadThresholds

if TYPE_CHECKING:
    from nomarr.components.ml.onnx.ml_discovery_comp import HeadInfo
    from nomarr.persistence.db import Database
    from nomarr.services.pipeline_svc import LibraryPipelineService


class CalibrationFacade:
    """The shipped calibration and the thresholds moods are decided with."""

    def __init__(self, db: Database, models_dir: str, pipeline: LibraryPipelineService) -> None:
        self._db = db
        self._models_dir = models_dir
        self._pipeline = pipeline

    def _heads(self) -> list[HeadInfo]:
        return sorted(discover_heads(self._models_dir, self._db), key=lambda head: head.name)

    def shipped_calibration(self) -> dict[str, Any]:
        """The calibration of every head Nomarr ships one for, under the labels the heads have now."""
        return {
            "release": CALIBRATION_RELEASE,
            "songs": CALIBRATION_SONGS,
            "outputs": [
                {
                    "head": head.name,
                    "label": label,
                    "p5": percentiles.p5,
                    "p95": percentiles.p95,
                    "spread": [int(count) for count in spread.split()],
                }
                for head in self._heads()
                if head.name in SHIPPED_PERCENTILES
                for label, percentiles, spread in zip(
                    head.labels, SHIPPED_PERCENTILES[head.name], SHIPPED_SPREAD[head.name], strict=True
                )
            ],
        }

    def list_head_thresholds(self) -> list[dict[str, Any]]:
        """Every discovered head with its tier thresholds (its own, or the defaults)."""
        overrides = load_head_thresholds(self._db)
        return [
            {
                "head": head.name,
                "backbone": head.backbone,
                "labels": list(head.labels),
                "thresholds": overrides.get(head.name, DEFAULT_HEAD_THRESHOLDS).to_dict(),
                "is_default": head.name not in overrides,
            }
            for head in self._heads()
        ]

    def set_head_thresholds(self, head_name: str, values: dict[str, Any] | None) -> bool:
        """Store one head's thresholds (None resets it to the defaults) and decide every song's moods again.

        The moods come from the stored scores, so the change reaches every song without a rescan.
        Returns whether that mood update started.

        Raises:
            LookupError: ``head_name`` is not a discovered head.
            ValueError: the values are out of range or out of order.
            RuntimeError: a mood update is running right now.

        """
        if head_name not in {head.name for head in self._heads()}:
            msg = f"Unknown head: {head_name}"
            raise LookupError(msg)
        thresholds = HeadThresholds.from_dict(values) if values is not None else None
        if self._pipeline.is_calibration_apply_running():
            msg = "Moods are being updated; try again when that finishes"
            raise RuntimeError(msg)
        save_head_thresholds(self._db, head_name, thresholds)
        bulk_set_not_calibrated(self._db)
        return self._pipeline.start_calibration_apply()
