"""Calibration for the interface: what Nomarr ships, and the cut-offs of each label."""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING, Any

from nomarr.components.library.library_song_state_comp import bulk_set_not_calibrated
from nomarr.components.ml.calibration.ml_calibration_comp import SHIPPED_TIER_CUTOFFS
from nomarr.components.ml.calibration.ml_calibration_state_comp import load_cutoff_overrides, save_cutoff_override
from nomarr.components.ml.onnx.ml_discovery_comp import discover_heads
from nomarr.helpers.constants.calibration import (
    CALIBRATION_RELEASE,
    CALIBRATION_SONGS,
    SHIPPED_PERCENTILES,
    SHIPPED_SPREAD,
)
from nomarr.helpers.dataclasses.tier_cutoffs_dataclass import TierCutoffs

if TYPE_CHECKING:
    from nomarr.components.ml.onnx.ml_discovery_comp import HeadInfo
    from nomarr.persistence.db import Database
    from nomarr.services.pipeline_svc import LibraryPipelineService


class CalibrationFacade:
    """The shipped calibration and the cut-offs moods are decided with."""

    def __init__(self, db: Database, models_dir: str, pipeline: LibraryPipelineService) -> None:
        self._db = db
        self._models_dir = models_dir
        self._pipeline = pipeline
        # Changes are taken one at a time, from reading the stored cut-offs to starting the mood update:
        # two made together would each read the same stored values and the later write would drop the other.
        self._cutoffs_lock = threading.Lock()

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

    def list_cutoffs(self) -> list[dict[str, Any]]:
        """Every output with shipped cut-offs: the ones in force (its own, or the shipped) and the shipped ones."""
        overrides = load_cutoff_overrides(self._db)
        return [
            {
                "head": head.name,
                "output_index": index,
                "backbone": head.backbone,
                "label": label,
                "cutoffs": overrides.get((head.name, index), SHIPPED_TIER_CUTOFFS[head.name, index]).to_dict(),
                "shipped": SHIPPED_TIER_CUTOFFS[head.name, index].to_dict(),
                "is_default": (head.name, index) not in overrides,
            }
            for head in self._heads()
            for index, label in enumerate(head.labels)
            if (head.name, index) in SHIPPED_TIER_CUTOFFS
        ]

    def set_cutoffs(self, head_name: str, output_index: int, values: dict[str, Any] | None) -> bool:
        """Store the cut-offs of one label (None returns it to the shipped ones) and decide every song's moods again.

        The moods come from the stored scores, so the change reaches every song without a rescan.
        Returns whether that mood update started.

        Raises:
            LookupError: the head is not discovered, or the output has no shipped cut-offs.
            ValueError: the values are out of range or out of order.
            RuntimeError: a mood update is running right now.

        """
        if not any(item["head"] == head_name and item["output_index"] == output_index for item in self.list_cutoffs()):
            msg = f"Unknown output: {head_name} {output_index}"
            raise LookupError(msg)
        cutoffs = TierCutoffs.from_dict(values) if values is not None else None
        with self._cutoffs_lock:
            if self._pipeline.is_calibration_apply_running():
                msg = "Moods are being updated; try again when that finishes"
                raise RuntimeError(msg)
            save_cutoff_override(self._db, (head_name, output_index), cutoffs)
            bulk_set_not_calibrated(self._db)
            return self._pipeline.start_calibration_apply()
