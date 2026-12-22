"""DTOs for calibration-related operations.

Cross-layer data contracts for calibration service operations (used by services and interfaces).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class WriteCalibratedTagsParams:
    """Parameters for workflows/calibration/write_calibrated_tags_wf.py::write_calibrated_tags_wf."""

    file_path: str
    models_dir: str
    namespace: str
    version_tag_key: str
    calibrate_heads: bool


@dataclass
class LibraryCalibrationStatus:
    """Calibration status for a single library (derived from file-level tracking)."""

    library_id: str  # Natural library ``name`` token per mechanism-A
    library_name: str
    total_files: int
    current_count: int  # Files with current calibration
    outdated_count: int  # Files with outdated or missing calibration
    percentage: float  # current_count / total_files * 100


@dataclass
class GlobalCalibrationStatus:
    """Global calibration status with per-library breakdown."""

    global_version: str | None  # MD5 hash of all calibrations combined
    last_run: int | None  # Unix timestamp (ms) of last calibration generation
    libraries: list[LibraryCalibrationStatus]
