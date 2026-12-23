"""Per-folder scan progress is written at most once per interval."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.library.scan_lifecycle_comp import ScanProgressThrottle
from nomarr.helpers.constants.worker_limits import SCAN_PROGRESS_INTERVAL_MS
from nomarr.helpers.dataclasses.library_dataclass import Library

_LIB = Library(name="Main", root_path="/music")


class _Clock:
    def __init__(self) -> None:
        self.now = 10_000

    def __call__(self) -> int:
        return self.now


@pytest.mark.spec("20261223-084721-per-folder-scan-progress-is-written-at-most-once-per-interval")
@pytest.mark.unit
def test_progress_is_written_first_then_at_most_once_per_interval() -> None:
    clock = _Clock()
    throttle = ScanProgressThrottle(MagicMock(), _LIB, clock_ms=clock)
    with patch("nomarr.components.library.scan_lifecycle_comp.update_scan_progress") as write:
        throttle.record(1)  # first value: always written
        clock.now += SCAN_PROGRESS_INTERVAL_MS - 1
        throttle.record(2)  # inside the interval: held back
        throttle.record(3)
        clock.now += 1
        throttle.record(4)  # interval reached: written, with the latest value
        throttle.record(5)  # same instant: held back
        clock.now += 5 * SCAN_PROGRESS_INTERVAL_MS
        throttle.record(6)

    assert [call.kwargs["progress"] for call in write.call_args_list] == [1, 4, 6]


@pytest.mark.spec("20261223-084721-per-folder-scan-progress-is-written-at-most-once-per-interval")
@pytest.mark.unit
def test_thousands_of_folders_in_a_few_seconds_write_a_few_times() -> None:
    clock = _Clock()
    throttle = ScanProgressThrottle(MagicMock(), _LIB, clock_ms=clock)
    with patch("nomarr.components.library.scan_lifecycle_comp.update_scan_progress") as write:
        for folder in range(5000):
            clock.now += 1  # 1 ms per folder: 5 s in all
            throttle.record(folder)

    assert write.call_count == 5
