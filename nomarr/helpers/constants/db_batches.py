"""Batch sizes that keep database work inside the load limits.

No statement runs longer than 1 s, no row lock is held longer than 1 s (target 0.5 s), and no query
matches more than 4,000 composite keys in one list.

Every size below was timed on the production-size copy (nomarr-perf-pg, 46,464 songs,
2026-12-22). Change a size only with a new measurement, and update its note.
"""

from __future__ import annotations

#: Most songs in one mood replacement batch. A chunk of 1,000 songs that also
#: removed about 11,000 retired share tags held row locks 327-371 ms.
MOOD_WRITE_BATCH = 1000

#: Paths per ``IN`` list when resolving song locators. One library-sized resolve of
#: 24,000 songs took 0.35 s in chunks of this size.
SONG_RESOLVE_BATCH = 5000

#: New songs inserted per transaction. 500 held row locks 441 ms; 1,000 held 1.5 s.
SONG_INSERT_BATCH = 500

#: Songs deleted per statement and transaction by a scan's cleanup. Each deleted song cascades
#: to its tag assignments, states and vectors, so the chunk is kept at the insert batch size
#: to bound how long one transaction holds those row locks.
SONG_DELETE_BATCH = 500

#: Embeddings moved from the hot to the cold tier per statement. Each row is also added
#: to the cold HNSW index: 200 rows took 430-480 ms, 250 took 530-550 ms, 1,000 took 2.4 s.
VECTOR_DRAIN_BATCH = 200

#: Longest wait for the table locks of a library clear before it gives up. The clear
#: itself takes about 20 ms; waiting longer would queue every other query behind it.
LIBRARY_CLEAR_LOCK_TIMEOUT_MS = 1000

#: Characters of a song's audio fingerprint grouped on to find identical fingerprints. Grouping on
#: the whole 1.8 KB value took 3.0 s (it unpacks every stored fingerprint); the first 120 characters
#: took 0.7 s on the production-size library and found 915 groups where whole values give 911 (the
#: candidates are then compared in full).
FINGERPRINT_PREFIX_CHARS = 120

#: Songs per ``IN`` list when reading their tag assignments; stays under the 4,000-key list limit.
#: Not timed on the production-size copy.
TAG_READ_SONG_BATCH = 1000

#: Reviewed pairs ("keep both") inserted per statement: three bound values each, so well under the
#: driver's limit of bound values per statement even for a group of hundreds of songs.
DISMISSAL_INSERT_BATCH = 5000

#: Unused tag definitions deleted per statement and transaction. A rescoring can leave hundreds of
#: thousands (902,857 on the production library, which one statement could not delete in 30 s).
#: Timed on a copy with 900,000 unused tags: 2,000 took 220 ms, 5,000 took 630 ms.
TAG_DELETE_BATCH = 2000
