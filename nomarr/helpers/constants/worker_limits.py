"""Fixed bounds of the background workers and the worker pool."""

from __future__ import annotations

#: A worker shuts down after this many consecutive failures.
MAX_CONSECUTIVE_ERRORS = 10

#: Seconds without work after which the worker evicts its model cache (matches the default).
CACHE_IDLE_TIMEOUT_S = 40

#: Seconds a worker backs off after both its VRAM and RAM headroom checks fail.
RESOURCE_EXHAUSTED_BACKOFF_S = 30.0

#: Memory one file is estimated to need when checking headroom (MB): VRAM and RAM.
WORKER_VRAM_ESTIMATE_MB = 8192
WORKER_RAM_ESTIMATE_MB = 2048

#: Seconds a worker shutting down waits for its pending write.
WORKER_PENDING_WRITE_TIMEOUT_S = 30

#: Files a library needs tagged before it is calibrated automatically.
INTERNAL_CALIBRATION_MIN_FILES = 100

#: The configured tagger worker count is clamped to this range.
TAGGER_WORKER_COUNT_MIN = 1
TAGGER_WORKER_COUNT_MAX = 8
