"""Per-classifier tier thresholds.

Each classification head carries its own thresholds rather than one global set. The defaults are the
original restrictive values, set from one collection; they are meant to be tuned per head as head
streams are gathered from more libraries.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any

from nomarr.helpers.constants.head_tiers import (
    DEFAULT_MAX_STD_ANY,
    DEFAULT_MAX_STD_REGULAR,
    DEFAULT_MAX_STD_STRICT,
    DEFAULT_TIER_LOOSE,
    DEFAULT_TIER_REGULAR,
    DEFAULT_TIER_STRICT,
)


@dataclass(frozen=True)
class HeadThresholds:
    """Calibrated-score cut-offs and segment-stability caps for one head.

    A label reaches ``loose`` / ``regular`` / ``strict`` when its calibrated
    score is at or above that value. Segment variation (std across the song's
    segments, on the calibrated scale) caps the tier: at or above
    ``max_std_strict`` it can be at most regular, at or above
    ``max_std_regular`` at most loose, and at or above ``max_std_any`` it gets
    no tier.
    """

    loose: float = DEFAULT_TIER_LOOSE
    regular: float = DEFAULT_TIER_REGULAR
    strict: float = DEFAULT_TIER_STRICT
    max_std_strict: float = DEFAULT_MAX_STD_STRICT
    max_std_regular: float = DEFAULT_MAX_STD_REGULAR
    max_std_any: float = DEFAULT_MAX_STD_ANY

    def __post_init__(self) -> None:
        for item in fields(self):
            value = getattr(self, item.name)
            if not isinstance(value, int | float) or isinstance(value, bool) or not 0.0 < float(value) <= 1.0:
                msg = f"{item.name} must be a number in (0, 1], got {value!r}"
                raise ValueError(msg)
        if not self.loose <= self.regular <= self.strict:
            msg = "tier cut-offs must rise: loose <= regular <= strict"
            raise ValueError(msg)
        if not self.max_std_strict <= self.max_std_regular <= self.max_std_any:
            msg = "stability caps must rise: max_std_strict <= max_std_regular <= max_std_any"
            raise ValueError(msg)

    def to_dict(self) -> dict[str, float]:
        return {key: float(value) for key, value in asdict(self).items()}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HeadThresholds:
        known = {item.name for item in fields(cls)}
        unknown = set(data) - known
        if unknown:
            msg = f"unknown threshold fields: {sorted(unknown)}"
            raise ValueError(msg)
        return cls(**{key: float(value) for key, value in data.items()})


DEFAULT_HEAD_THRESHOLDS = HeadThresholds()
