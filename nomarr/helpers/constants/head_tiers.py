"""Default tier cut-offs and stability caps of a head."""

from __future__ import annotations

#: A song's calibrated score must reach this for the loose, regular and strict tier.
DEFAULT_TIER_LOOSE = 0.6
DEFAULT_TIER_REGULAR = 0.75
DEFAULT_TIER_STRICT = 0.8

#: Segment variation (std on the calibrated scale) at or above these caps the tier at regular,
#: at loose, and (for the last) removes the tier.
DEFAULT_MAX_STD_STRICT = 0.08
DEFAULT_MAX_STD_REGULAR = 0.15
DEFAULT_MAX_STD_ANY = 0.25
