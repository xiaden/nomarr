"""Calibration: rescaling raw model outputs to a common scale.

Every head uses only a part of its range and each a different one. Each output is rescaled between the
percentiles Nomarr ships for it (``SHIPPED_PERCENTILES``), so all models use comparable scores.
"""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING

import numpy as np

from nomarr.helpers.constants.calibration import (
    CALIBRATION_RELEASE,
    SHIPPED_CUTOFFS,
    SHIPPED_PERCENTILES,
    Percentiles,
)
from nomarr.helpers.dataclasses.song_tag_dataclass import MoodAssignments
from nomarr.helpers.dataclasses.tier_cutoffs_dataclass import TierCutoffs

if TYPE_CHECKING:
    from collections.abc import Mapping

    from nomarr.helpers.dataclasses.tags_dataclass import Tags

CalibrationKey = tuple[str, int]
"""``(head name, output index)``: the index stays when a user renames the output's label."""

SHIPPED_CALIBRATION: Mapping[CalibrationKey, Percentiles] = {
    (head, index): percentiles
    for head, outputs in SHIPPED_PERCENTILES.items()
    for index, percentiles in enumerate(outputs)
}

SHIPPED_TIER_CUTOFFS: Mapping[CalibrationKey, TierCutoffs] = {
    (head, index): TierCutoffs(*cutoffs)
    for head, outputs in SHIPPED_CUTOFFS.items()
    for index, cutoffs in enumerate(outputs)
}

# Bump when what applying the calibration writes changes, so every song is written again.
# 2: the tonal share was dropped. 3: the nom:share-* tags are no longer written.
MOOD_TAGS_FORMAT = 3


def calibration_version(labels: Mapping[CalibrationKey, str]) -> str:
    """The version a song's moods must carry to be current.

    Covers the shipped percentiles and cut-offs, ``MOOD_TAGS_FORMAT`` and *labels*, the name each output has now.
    """
    parts = []
    for key, p in sorted(SHIPPED_CALIBRATION.items()):
        cutoffs = SHIPPED_TIER_CUTOFFS[key]
        head, index = key
        parts.append(
            f"{head}:{index}:{labels.get(key, '')}:{p.p5}:{p.p95}:{cutoffs.loose}:{cutoffs.regular}:{cutoffs.strict}"
        )
    text = "|".join([f"release={CALIBRATION_RELEASE}", *parts, f"moods={MOOD_TAGS_FORMAT}"])
    return hashlib.md5(text.encode(), usedforsecurity=False).hexdigest()


def mood_tags_to_assignments(mood_tags: Tags | None) -> MoodAssignments | None:
    """Canonicalize aggregated mood tags into the tag owner's assignment value.

    The tag owner validates and canonicalizes again before SQL; this conversion
    only maps the aggregation output's unprefixed tier names (``mood-strict``)
    onto the owner's literal ``nom:`` tiers and normalizes values to strings.

    ``None`` means no mood output: the owner's clear-all representation; the owner still records the song's mood version, so a
    song decided to have no moods is recorded.
    """
    if mood_tags is None:
        return None
    tiers: dict[str, tuple[str, ...]] = {}
    for tag in mood_tags:
        normalized = tag.name if tag.name.startswith("nom:") else f"nom:{tag.name}"
        tiers[normalized] = tuple(str(value) for value in tag.values)
    return MoodAssignments(
        strict=tiers.get("nom:mood-strict", ()),
        regular=tiers.get("nom:mood-regular", ()),
        loose=tiers.get("nom:mood-loose", ()),
    )


def apply_minmax_calibration(raw_score: float, percentiles: Percentiles) -> float:
    """Rescale a raw score so that p5 becomes 0 and p95 becomes 1; scores beyond them are clamped."""
    p5, p95 = percentiles
    if p95 <= p5:
        return raw_score
    return max(0.0, min(1.0, (raw_score - p5) / (p95 - p5)))


def apply_minmax_calibration_array(raw: np.ndarray, percentiles: Percentiles | None) -> np.ndarray:
    """:func:`apply_minmax_calibration` over a whole per-patch stream (same rules, vectorised)."""
    values = np.asarray(raw, dtype=np.float64)
    if percentiles is None or percentiles.p95 <= percentiles.p5:
        return values
    p5, p95 = percentiles
    result: np.ndarray = np.clip((values - p5) / (p95 - p5), 0.0, 1.0)
    return result
