"""How finely each backbone's embedding stream is cut into sections, and where it is stored.

The threshold is the unit-vector distance from a section's running centroid at which a
patch starts a new section (``segment_stream``). Defaults are measured, not chosen:
``scripts/segmentation_research/measure_uniqueness.py`` swept it on 500 songs of a
46,464-song library (2026-11-16) and compared four measures of section uniqueness
against random cuts with the same section count. Explained variance peaked at effnet
0.60-0.65 (8-10 sections per song) and musicnn 0.50-0.55 (6-8), and recurrence (the
music coming back) agreed at effnet 0.60 and musicnn 0.55. Overrides are editable in
Research -> Advanced.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from nomarr.persistence.db import Database

DEFAULT_SECTION_THRESHOLDS: dict[str, float] = {"effnet": 0.60, "musicnn": 0.55}
SECTION_THRESHOLD_RANGE = (0.30, 1.50)  # finer than 0.30 cuts every few patches; 1.05+ is one section


def section_threshold_problem(value: float) -> str | None:
    """Why *value* is not a usable threshold, or ``None`` when it is."""
    low, high = SECTION_THRESHOLD_RANGE
    if not isinstance(value, int | float) or isinstance(value, bool) or not low <= float(value) <= high:
        return f"Section threshold must be a number from {low} to {high}"
    return None


def load_section_thresholds(db: Database) -> dict[str, float]:
    """The threshold in use for every known backbone: its override, else the measured default."""
    stored = db.app.get_section_thresholds()
    result = dict(DEFAULT_SECTION_THRESHOLDS)
    for backbone, value in stored.items():
        if backbone in result and section_threshold_problem(value) is None:
            result[backbone] = float(value)
    return result


def save_section_threshold(db: Database, backbone: str, value: float | None) -> None:
    """Store one backbone's threshold, or return it to the default when ``value`` is None.

    Raises:
        LookupError: ``backbone`` has no section threshold.
        ValueError: ``value`` is outside ``SECTION_THRESHOLD_RANGE``.

    """
    if backbone not in DEFAULT_SECTION_THRESHOLDS:
        msg = f"Unknown backbone: {backbone}"
        raise LookupError(msg)
    if value is not None and (problem := section_threshold_problem(value)) is not None:
        raise ValueError(problem)
    stored = db.app.get_section_thresholds()
    if value is None:
        stored.pop(backbone, None)
    else:
        stored[backbone] = float(value)
    db.app.set_section_thresholds(stored)
