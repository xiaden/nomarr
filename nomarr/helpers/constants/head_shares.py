"""Which class each head's "x% <class>" share reads.

The two classes of a head are not independent: not_happy is happy inverted. So each two-class head
gets one share, for one class: "this song is 38% happy". The other class is that share's complement
in meaning, never a second independent number.

Keyed by model stem; the class is an output index (a label renamed by hand still points
at the same output). The mood index and the research scripts read the classes.
"""

from __future__ import annotations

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
