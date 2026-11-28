"""Name the calling thread at the OS level and, optionally, set its own nice value.

Python 3.12 does not pass a thread's name to the OS: ``top -H``, ``ps -L`` and
``renice`` see every thread of a worker as ``python3``. The decode and database-write
threads are named so they can be picked out.

A process at nice 19 beside other work leaves the threads that write results waiting for CPU: a song's write
takes 38 ms alone but 350-870 ms there. Those threads may get their own nice value (NOMARR_IO_THREAD_NICE).
Linux keeps a nice value per thread and a new thread inherits its creator's, so each pool thread sets its own
as it starts; going below the process's value needs RLIMIT_NICE.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import logging
import os
import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

logger = logging.getLogger(__name__)

_PR_SET_NAME = 15
_OS_NAME_BYTES = 15  # the kernel keeps 15 bytes plus the terminating NUL


def set_os_thread_name(name: str) -> None:
    """Set the calling thread's OS name (Linux; elsewhere, or on failure, nothing happens)."""
    if not sys.platform.startswith("linux"):
        return
    try:
        libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)
        libc.prctl(_PR_SET_NAME, name.encode()[:_OS_NAME_BYTES], 0, 0, 0)
    except (OSError, AttributeError):
        return


def set_thread_nice(nice: int) -> bool:
    """Set the calling thread's nice value (Linux keeps one per thread). False if refused."""
    try:
        os.setpriority(os.PRIO_PROCESS, 0, nice)  # who=0: the calling thread on Linux
    except (OSError, AttributeError) as error:
        logger.warning("Could not set thread nice to %d (%s); it keeps %d", nice, error, os.nice(0))
        return False
    return True


def thread_initializer(name: str, nice: int | None = None) -> Callable[[], None]:
    """A ``ThreadPoolExecutor`` initializer: OS name *name* and, if given, nice *nice*."""

    def initialize() -> None:
        set_os_thread_name(name)
        if nice is not None:
            set_thread_nice(nice)

    return initialize
