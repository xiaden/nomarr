"""Tests for the per-worker rate limit on idle pipeline-completion checks."""

from __future__ import annotations

import pytest

from nomarr.services.workers.discovery_worker import IDLE_PIPELINE_CHECK_INTERVAL_S, _IdleCheckLimiter

pytestmark = [pytest.mark.unit]


class TestIdleCheckLimiter:
    """Idle workers must not poll pipeline completion every second."""

    @pytest.mark.spec("20261221-073411-a-library-with-no-ml-work-left-is-completed-by-an-idle-worker-and-queues")
    def test_idle_polls_check_once_per_interval(self) -> None:
        """fix #195, idle ML workers check pipeline completion on an interval, not every second."""
        limiter = _IdleCheckLimiter()
        checks = sum(limiter.due(float(t)) for t in range(61))  # 61 one-second idle polls
        assert IDLE_PIPELINE_CHECK_INTERVAL_S >= 30.0
        assert checks <= 3

    @pytest.mark.spec("20261221-073411-a-library-with-no-ml-work-left-is-completed-by-an-idle-worker-and-queues")
    def test_first_idle_poll_checks_and_work_resets(self) -> None:
        """fix #195, the first idle poll after work still checks promptly."""
        limiter = _IdleCheckLimiter()
        assert limiter.due(100.0) is True
        assert limiter.due(101.0) is False
        limiter.reset()
        assert limiter.due(102.0) is True
