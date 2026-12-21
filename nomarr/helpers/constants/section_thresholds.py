"""How finely each backbone's embedding stream is cut into sections.

The threshold is the unit-vector distance from a section's running centroid at which a
patch starts a new section (``segment_stream``). The values are measured, not chosen:
``scripts/segmentation_research/measure_uniqueness.py`` swept it on 500 songs of a
46,464-song library (2026-11-16) and compared four measures of section uniqueness
against random cuts with the same section count. Explained variance peaked at effnet
0.60-0.65 (8-10 sections per song) and musicnn 0.50-0.55 (6-8), and recurrence (the
music coming back) agreed at effnet 0.60 and musicnn 0.55.

The section threshold is not a setting; the measured values are research constants.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Mapping

SECTION_THRESHOLDS: Final[Mapping[str, float]] = MappingProxyType({"effnet": 0.60, "musicnn": 0.55})
