"""DTOs for recalibration service operations.

Cross-layer data contracts for recalibration service (used by services and interfaces).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ApplyCalibrationResult:
    """Result from applying calibration to library files."""

    processed: int
    failed: int
    total: int
    message: str
    cancelled: bool = False
