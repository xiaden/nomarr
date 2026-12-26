"""Names and formats of the tags Nomarr writes into audio files."""

from __future__ import annotations

from typing import Final

NOM_PREFIX: Final = "nom:"
"""Prefix of every Nomarr tag name, in the database and in files."""

KNOWN_BACKBONES: Final = ("effnet", "musicnn", "yamnet", "vggish")
"""Embedding backbones whose name a versioned head tag key carries (``happy_musicnn_mood_happy-msd-musicnn-1``)."""

CONVERSION_NOTE_NAME: Final = "nom:conversionnote"
"""The file-only note of what a converted (or dismissed) file was made from. Bookkeeping, not a tag: never in the database's tags."""

ITUNES_FREEFORM_PREFIX: Final = "----:com.apple.iTunes:"
"""Prefix of an MP4 freeform atom name."""

NAVIDROME_FLOAT_TYPE: Final = "float"
"""Navidrome custom-tag ``Type`` for a decimal score (``model/tag_mappings.go``: ``TagTypeFloat``)."""

MINMAX_CALIBRATION_ID_PREFIX: Final = "minmax_"
"""Start of the calibration id of an output rescaled with its p5/p95 calibration (``minmax_<def hash>``)."""

TAG_VALUE_MAX_LENGTH: Final = 255
"""Longest tag value the database holds (``tags.value``); a longer value from a file is cut to it."""
