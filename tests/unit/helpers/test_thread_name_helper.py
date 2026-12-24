"""Pool threads get an OS name and, when asked, their own nice value.

The decode and database-write threads may run at a better nice value than the rest of a worker.
Linux keeps a nice value per thread, so each thread sets its own as it starts; the OS name lets the
host see which threads those are.
"""

from __future__ import annotations

import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from nomarr.helpers.thread_name_helper import thread_initializer

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="per-thread names and nice are Linux")


def _in_pool(initializer) -> tuple[str, int, int]:
    """(OS name, own nice, caller's nice) seen from inside a pool thread."""

    def probe() -> tuple[str, int, int]:
        comm = Path(f"/proc/self/task/{threading.get_native_id()}/comm").read_text().strip()
        return comm, os.getpriority(os.PRIO_PROCESS, 0), os.getpriority(os.PRIO_PROCESS, main_tid)

    main_tid = threading.get_native_id()
    with ThreadPoolExecutor(max_workers=1, initializer=initializer) as pool:
        return pool.submit(probe).result()


@pytest.mark.spec("20261221-073411-worker-pool-threads-take-a-kernel-visible-name-and-may-set-their-own-nic")
@pytest.mark.unit
@pytest.mark.proves("Worker pool threads take an OS-level thread name (truncated to the kernel's 15 bytes)")
def test_a_pool_thread_takes_the_os_name_and_its_own_nice() -> None:
    before = os.getpriority(os.PRIO_PROCESS, 0)
    target = min(before + 3, 19)  # raising nice needs no privilege
    comm, own, caller = _in_pool(thread_initializer("nomarr-decode-long-name", target))
    assert comm == "nomarr-decode-l"  # the kernel keeps 15 bytes
    assert own == target
    assert caller == before  # only that thread changed


@pytest.mark.spec("20261221-073411-worker-pool-threads-take-a-kernel-visible-name-and-may-set-their-own-nic")
@pytest.mark.unit
@pytest.mark.proves("with no value the thread inherits")
def test_without_a_nice_value_the_thread_inherits() -> None:
    before = os.getpriority(os.PRIO_PROCESS, 0)
    comm, own, _ = _in_pool(thread_initializer("nomarr-write"))
    assert (comm, own) == ("nomarr-write", before)


@pytest.mark.spec("20261221-073411-worker-pool-threads-take-a-kernel-visible-name-and-may-set-their-own-nic")
@pytest.mark.unit
@pytest.mark.proves("if the OS refuses the value the thread keeps running at its inherited value")
def test_a_refused_nice_value_leaves_the_thread_running_at_its_inherited_value() -> None:
    before = os.getpriority(os.PRIO_PROCESS, 0)
    if before == -20 or os.geteuid() == 0:
        pytest.skip("cannot be refused here")
    import resource

    if resource.getrlimit(resource.RLIMIT_NICE)[0] >= 20 - (before - 1):
        pytest.skip("RLIMIT_NICE allows it here")
    _, own, _ = _in_pool(thread_initializer("nomarr-write", before - 1))
    assert own == before
