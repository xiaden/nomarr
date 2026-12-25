"""Which tier a calibrated score reaches."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.tier_cutoffs_dataclass import TierCutoffs


def reached_tier(score: float, cutoffs: TierCutoffs) -> str | None:
    """The highest tier (``"high"`` = strict, ``"medium"`` = regular, ``"low"`` = loose) whose cut-off *score* reaches.

    Equal to the cut-off counts as reached. ``None`` when it is below the loose cut-off.
    """
    if score >= cutoffs.strict:
        return "high"
    if score >= cutoffs.regular:
        return "medium"
    if score >= cutoffs.loose:
        return "low"
    return None
