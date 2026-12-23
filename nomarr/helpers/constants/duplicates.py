"""What counts as a duplicate song, and how a group is presented."""

from __future__ import annotations

#: Cosine similarity of two songs' stored vectors at or above which they sound the same. Same-recording pairs
#: of a 46,000-song library have a median of 0.9997 (600 pairs sampled, effnet), so the bar sits just under
#: that: a different master or an edit is below it. A guess for non-duplicates, not measured against them.
SOUND_DUPLICATE_MIN_SIMILARITY = 0.995

#: Most seconds two songs' lengths may differ for a fingerprint or sound match to count (an encoder's
#: padding is well under a second; a different edit differs by more). The fingerprint covers only the
#: first minute, which a radio edit and an extended mix can share.
DUPLICATE_MAX_DURATION_DIFF_S = 2.0

#: A member that sounds less like the suggested keeper than this is flagged: the files may not be
#: the same recording even though their tags or fingerprints agree.
SOUND_DOUBT_BELOW_SIMILARITY = 0.95

#: Largest group the list shows; a bigger one is a sign of a bad match (silence, a shared tag) and is
#: cut at this many songs, noted as truncated.
MAX_GROUP_SONGS = 50

#: Groups per page in Curate.
GROUPS_PER_PAGE = 25

#: Extensions of lossless containers, used only to suggest which copy to keep.
LOSSLESS_EXTENSIONS = frozenset({"flac", "wav", "aiff", "aif", "alac", "ape", "wv"})

#: How long a finished duplicate scan answers further page requests before it is made again.
SCAN_CACHE_SECONDS = 60.0
