"""Bounds of audio fingerprinting and library move detection."""

from __future__ import annotations

#: Most songs one chromaprint lookup returns; a longer match list is reported as incomplete.
CHROMAPRINT_MATCH_LIMIT = 50

#: Seconds of audio fingerprinted (the start of the song): balances speed against accuracy.
CHROMAPRINT_SPAN_SECONDS = 60
