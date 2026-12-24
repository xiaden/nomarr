"""Bounds of the genre sound check."""

from __future__ import annotations

#: Voters per song: a guess, not a measured number. The index keeps more neighbours (NEIGHBOURS) so
#: that skipping same-artist and untagged ones still leaves the full count for nearly every song.
#: Measured on 42,881 genre-tagged songs: 60 neighbours gave 1.6% of songs all 60 voters (median
#: 49); 200 neighbours give 99.3% (median 60, none under 5).
VOTERS = 60

#: Neighbours kept per song in the sound index: enough that VOTERS remain after genre_sound skips
#: same-artist and untagged neighbours.
NEIGHBOURS = 200

#: How long an unreachable Wikipedia answer is cached before asking again (10 minutes), in ms.
WIKI_UNREACHABLE_RETRY_MS = 10 * 60_000
