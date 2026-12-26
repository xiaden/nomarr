"""Fixed bounds of the background workers and the worker pool."""

from __future__ import annotations

#: A worker shuts down after this many consecutive failures.
MAX_CONSECUTIVE_ERRORS = 10

#: A tag extraction thread that hit a database or library-folder fault, or whose songs failed
#: ``MAX_CONSECUTIVE_ERRORS`` times in a row, waits this long (doubling up to the maximum)
#: before it claims again. It never ends: nothing restarts it.
TAG_EXTRACTION_BACKOFF_INITIAL_S = 5.0
TAG_EXTRACTION_BACKOFF_MAX_S = 120.0

#: Seconds without work after which the worker evicts its model cache. Production logs
#: (2026-12-22 07:13 to 08:11) showed about 17 unload/reload cycles of all 13 models in an
#: hour at 40 s, with idle gaps of up to about 8.5 minutes, while both workers together
#: held about 2.4 GB of VRAM. 600 s covers those gaps and still returns the GPU to other
#: programs after ten quiet minutes.
CACHE_IDLE_TIMEOUT_S = 600

#: Seconds a worker backs off when there is too little RAM to load its models, or its library is unavailable.
RESOURCE_EXHAUSTED_BACKOFF_S = 30.0

#: The worker pool is compared with what the machine has room for this often, and changed by one
#: worker after this many checks in a row that ask for the same change, so a short spike moves nothing.
POOL_CHECK_INTERVAL_S = 30.0
POOL_STEADY_CHECKS = 3

#: While songs are analysed, their new vectors join the index at least this far apart. An insert costs
#: about 4 ms per vector, so 800 songs (three minutes on an RTX 2080 Ti) take the database about 10 s.
PROMOTION_INTERVAL_S = 180.0

#: A worker's memory need is the highest of its last readings, one per pool check (10 minutes).
WORKER_USE_READINGS = 20

#: Seconds a worker taken out of the pool has to finish its song before it is terminated.
WORKER_STOP_TIMEOUT_S = 10.0

#: Seconds between a worker's looks whether models that had to go to the CPU fit on the GPU again.
GPU_RETURN_CHECK_S = 300.0

#: Seconds a worker shutting down waits for its pending write.
WORKER_PENDING_WRITE_TIMEOUT_S = 30

#: The most tagger workers that may run: a configured number is clamped to this range, and the
#: automatic choice stays inside it.
TAGGER_WORKER_COUNT_MIN = 1
TAGGER_WORKER_COUNT_MAX = 8

#: A tag extraction worker whose hydration a library lifecycle operation (a tag write)
#: refused waits this long, doubling per refusal up to the maximum, before it claims again.
HYDRATION_DEFER_INITIAL_S = 1.0
HYDRATION_DEFER_MAX_S = 15.0

#: While a scan is still finding files, its running count of audio files found is
#: written at most this often, so the UI can count up without a write per folder.
DISCOVERY_PROGRESS_INTERVAL_MS = 1000

#: Songs the tag extraction worker reads before it hydrates them together in one transaction.
#: Claims never expire by lease (they are inserted without one and only a worker-system start
#: clears claims of workers that are not alive), so the cap does not protect a lease; it bounds
#: what is lost to a crash or a lifecycle refusal (one batch is re-read) and how long songs stay
#: ``not_hydrated`` while claimed. 100 is also the chunk size ``hydrate_songs_batch`` was written
#: for: one batch is one chunk, one transaction.
TAG_HYDRATION_BATCH_SIZE = 100

#: Longest the first song of a batch waits for the batch to fill before the batch is written. A
#: library that yields files slower than 100 per interval (about 50 ms each at 5 s) still shows
#: progress every few seconds; this stays far below the 30 s worker heartbeat timeout
#: (``DEFAULT_HEARTBEAT_TIMEOUT_MS``), after which a worker's claims count as stale.
TAG_HYDRATION_BATCH_MAX_WAIT_S = 5.0

#: A scan writes its per-folder progress (and heartbeat) at most this often. Staleness
#: is judged against a 5 minute heartbeat timeout, so one write a second keeps a
#: running scan fresh while a scan over thousands of folders issues far fewer statements.
SCAN_PROGRESS_INTERVAL_MS = 1000

#: Seconds the API server waits for open requests (the UI's never-ending event stream) before it
#: cancels them and runs ``application.stop()``. Short, because the container's stop timeout is
#: 30 s and the stop itself needs most of it.
API_GRACEFUL_SHUTDOWN_S = 5

#: Seconds the application waits, per job, for a running pipeline job (conversion, tag write,
#: calibration) to stop at a file boundary during shutdown. Kept small: the container's stop
#: timeout is 30 s and the workers still have to be stopped after it.
JOBS_STOP_TIMEOUT_S = 5.0

#: Worker ids of the analysis pool start with this (``worker:tag:<n>``). The tag reader, the converter and the
#: tag cleaner claim under other ids, so freeing every claim under this prefix never touches theirs.
DISCOVERY_WORKER_ID_PREFIX = "worker:tag:"

#: Tries to give a claim back after a song's writes, and the wait between them. The write thread is the only
#: place that frees it while the worker lives; a database that is briefly away (a restart takes seconds) must not
#: leave the song claimed for good.
CLAIM_RELEASE_ATTEMPTS = 5
CLAIM_RELEASE_RETRY_S = 2.0
