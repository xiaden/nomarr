"""Keep the main process's heap from holding memory it has already freed.

glibc gives busy threads their own heap arenas (up to 8 per core) and keeps
freed memory in them. Nomarr's main process runs dozens of threads (request
pool, scan, conversion, tag writing), and on 2026-12-20 held 4.15 GB, about
2.6 GB of it in 38 arena-sized blocks, while its live Python data was a few
hundred MB.

Trimming is what returns it: a threaded test holding 3.1 GB after its data
was freed dropped to 0.1 GB on ``malloc_trim`` (about 0.3 s for that much,
far less when little is free); capping arenas alone saved about 16%.

``limit_heap_arenas`` caps the arenas once at start, ``start_heap_trimmer``
trims once a minute, and ``return_freed_memory`` trims right after a large
transient read. All do nothing where glibc is absent.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import gc
import logging
import threading

logger = logging.getLogger(__name__)

# mallopt parameter number for the arena cap (glibc malloc.h).
_M_ARENA_MAX = -8
HEAP_ARENAS = 2
TRIM_INTERVAL_S = 60.0


def _libc() -> ctypes.CDLL | None:
    name = ctypes.util.find_library("c")
    if name is None:
        return None
    try:
        libc = ctypes.CDLL(name)
    except OSError:
        return None
    if not hasattr(libc, "mallopt") or not hasattr(libc, "malloc_trim"):
        return None
    return libc


def limit_heap_arenas(arenas: int = HEAP_ARENAS) -> bool:
    """Cap glibc heap arenas for this process; call before starting threads. True if applied."""
    libc = _libc()
    if libc is None:
        return False
    applied = bool(libc.mallopt(_M_ARENA_MAX, arenas))
    if applied:
        logger.info("[memory] Heap arenas capped at %d", arenas)
    return applied


def return_freed_memory() -> None:
    """Collect garbage, then give freed heap pages back to the system."""
    gc.collect()
    libc = _libc()
    if libc is not None:
        libc.malloc_trim(0)


def start_heap_trimmer(interval_s: float = TRIM_INTERVAL_S) -> threading.Event | None:
    """Trim the heap every *interval_s* seconds in a daemon thread; set the returned event to stop it."""
    libc = _libc()
    if libc is None:
        return None
    stop = threading.Event()

    def run() -> None:
        while not stop.wait(interval_s):
            libc.malloc_trim(0)

    threading.Thread(target=run, name="heap-trimmer", daemon=True).start()
    return stop
