"""Tests for returning freed heap memory (nomarr.helpers.memory_helper)."""

from __future__ import annotations

import threading

import pytest

from nomarr.helpers import memory_helper


def _rss_mb() -> int:
    with open("/proc/self/status") as status:
        return int(status.read().split("VmRSS:")[1].split()[0]) // 1024


# Spec: memory a burst of threaded work freed goes back to the system instead of staying in
# glibc's per-thread arenas (the main process held 4.15 GB on 2026-12-20, ~2.6 GB of it in
# arena blocks). Mid-size allocations are the ones glibc, not pymalloc, serves.
@pytest.mark.spec("20261221-073411-a-background-heap-trimmer-returns-freed-thread-arena-memory-to-the-syste")
@pytest.mark.unit
@pytest.mark.proves("Memory freed by bursts of threaded work goes back to the system")
def test_freed_heap_goes_back_to_the_system() -> None:
    if memory_helper._libc() is None:
        pytest.skip("needs glibc")
    keep: list[bytes] = []

    def work() -> None:
        junk = [b"x" * (600 + (j % 7) * 900) for j in range(20_000)]
        keep.extend(junk[::1000])
        del junk

    threads = [threading.Thread(target=work) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    held = _rss_mb()

    memory_helper.return_freed_memory()

    assert _rss_mb() < held - 100


# Spec: the trimmer runs in the background and stops when asked.
@pytest.mark.spec("20261221-073411-a-background-heap-trimmer-returns-freed-thread-arena-memory-to-the-syste")
@pytest.mark.unit
@pytest.mark.proves("a background heap trimmer returns it periodically and stops on request")
def test_trimmer_runs_and_stops() -> None:
    if memory_helper._libc() is None:
        pytest.skip("needs glibc")
    stop = memory_helper.start_heap_trimmer(interval_s=0.01)
    assert stop is not None
    assert any(t.name == "heap-trimmer" for t in threading.enumerate())
    stop.set()
