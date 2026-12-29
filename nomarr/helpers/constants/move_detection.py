"""Bounds of audio fingerprinting and library move detection."""

from __future__ import annotations

#: Most songs one chromaprint lookup returns; a longer match list is reported as incomplete.
CHROMAPRINT_MATCH_LIMIT = 50

#: Seconds of audio fingerprinted (the start of the song): balances speed against accuracy.
CHROMAPRINT_SPAN_SECONDS = 60

#: Longest difference in duration, in seconds, between a new file and the song row it would
#: take over. The fingerprint covers only the first ``CHROMAPRINT_SPAN_SECONDS``, so a longer
#: or shorter edit with the same opening matches; the duration tells them apart.
MOVE_DURATION_TOLERANCE_SECONDS = 1.0

#: Files fingerprinted at once. Each fingerprint is a full decode (~250 ms, GIL released),
#: which made it ~90% of a new file's scan time when done one by one.
FINGERPRINT_WORKERS = 4

#: Longest one helper process may take over one file before it is stopped and the file counts as
#: one that cannot be decoded. Far above any real decode, hours-long files on a slow disk included.
FINGERPRINT_TIMEOUT_SECONDS = 600

#: A fingerprint helper process with no file for this long ends, giving its memory back.
FINGERPRINT_IDLE_SECONDS = 30
