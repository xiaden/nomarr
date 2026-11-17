"""Which class each head's "x% <class>" share reads, and the tag it is stored under.

The two classes of a head are not independent: not_happy is happy inverted. So each two-class head gets one
share, for one class: "this song is 38% happy". The other class is that share's complement in meaning, never a
second independent number.

Keyed by model stem; the class is an output index (a label renamed by hand still points
at the same output). Tags are ``nom:share-<slug>``, values whole percents ("38").
"""

from __future__ import annotations

SHARE_TAG_PREFIX = "nom:share-"

HEAD_SHARE_CLASSES: dict[str, tuple[int, str]] = {
    "approachability_2c-discogs-effnet-1": (1, "mainstream"),
    "engagement_2c-discogs-effnet-1": (1, "captivating"),
    "timbre-discogs-effnet-1": (0, "bright"),
    "danceability-msd-musicnn-1": (0, "danceable"),
    "gender-msd-musicnn-1": (0, "high-pitch-vocal"),  # share of the sung part
    "mood_aggressive-msd-musicnn-1": (0, "aggressive"),
    "mood_happy-msd-musicnn-1": (0, "happy"),
    "mood_party-msd-musicnn-1": (1, "party"),
    "mood_relaxed-msd-musicnn-1": (1, "relaxed"),
    "mood_sad-msd-musicnn-1": (1, "sad"),
    "voice_instrumental-msd-musicnn-1": (1, "vocals"),
}

SHARE_SLUGS: frozenset[str] = frozenset(slug for _index, slug in HEAD_SHARE_CLASSES.values())
# Shares no longer written but still owned, so the next publication removes them from songs
# that carry them: "tonal" went with the tonal_atonal head (2026-11-17).
RETIRED_SHARE_SLUGS: frozenset[str] = frozenset({"tonal"})
SHARE_TAG_NAMES: frozenset[str] = frozenset(f"{SHARE_TAG_PREFIX}{slug}" for slug in SHARE_SLUGS | RETIRED_SHARE_SLUGS)
