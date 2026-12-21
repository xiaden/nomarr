"""Unit tests for pipe-based health telemetry.

Tests cover:
- Frame parsing logic
- HealthMonitor status registry and state machine
- ComponentLifecycleHandler callback protocol
- Worker health frame emission
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.helpers.dto.health_dto import ComponentPolicy

# Test the frame prefix and parsing logic
HEALTH_FRAME_PREFIX = "HEALTH|"


class TestHealthMonitorStatusRegistry:
    """Tests for HealthMonitorService status registry."""

    @pytest.mark.spec("20261221-061019-health-monitoring-uses-deadline-driven-terminal-transitions")
    def test_set_failed_is_terminal(self) -> None:
        """set_failed should permanently mark component as failed."""
        from nomarr.services.health_monitor_svc import (
            HealthMonitorConfig,
            HealthMonitorService,
            _ComponentState,
        )

        monitor = HealthMonitorService(cfg=HealthMonitorConfig(), db=None)
        mock_handler = MagicMock()

        state = _ComponentState(
            handler=mock_handler,
            pipe_conn=MagicMock(),
            policy=ComponentPolicy(),
            status="healthy",
        )
        monitor._components["worker:tag:0"] = state

        monitor.set_failed("worker:tag:0")

        assert monitor.get_status("worker:tag:0") == "failed"
        mock_handler.on_status_change.assert_called_once()

    @pytest.mark.spec("20261221-061019-health-monitoring-uses-deadline-driven-terminal-transitions")
    def test_set_failed_is_idempotent(self) -> None:
        """set_failed should be idempotent (no callback on second call)."""
        from nomarr.services.health_monitor_svc import (
            HealthMonitorConfig,
            HealthMonitorService,
            _ComponentState,
        )

        monitor = HealthMonitorService(cfg=HealthMonitorConfig(), db=None)
        mock_handler = MagicMock()

        state = _ComponentState(
            handler=mock_handler,
            pipe_conn=MagicMock(),
            policy=ComponentPolicy(),
            status="healthy",
        )
        monitor._components["worker:tag:0"] = state

        monitor.set_failed("worker:tag:0")
        monitor.set_failed("worker:tag:0")  # Second call

        # Should only callback once
        assert mock_handler.on_status_change.call_count == 1

    @pytest.mark.spec("20261221-061019-health-monitoring-uses-deadline-driven-terminal-transitions")
    def test_cannot_reregister_failed_component(self) -> None:
        """Cannot re-register a component that is marked failed."""
        from nomarr.services.health_monitor_svc import (
            HealthMonitorConfig,
            HealthMonitorService,
            _ComponentState,
        )

        monitor = HealthMonitorService(cfg=HealthMonitorConfig(), db=None)
        mock_handler = MagicMock()

        state = _ComponentState(
            handler=mock_handler,
            pipe_conn=MagicMock(),
            policy=ComponentPolicy(),
            status="failed",
        )
        monitor._components["worker:tag:0"] = state

        # Try to re-register
        new_handler = MagicMock()
        monitor.register_component(
            component_id="worker:tag:0",
            handler=new_handler,
            pipe_conn=MagicMock(),
            policy=ComponentPolicy(),
        )

        # Should still be failed with old handler
        assert monitor.get_status("worker:tag:0") == "failed"
        assert monitor._components["worker:tag:0"].handler is mock_handler

    @pytest.mark.spec("20261221-061019-health-monitoring-uses-deadline-driven-terminal-transitions")
    def test_pipe_closed_transitions_to_dead(self) -> None:
        """Pipe EOF should transition component to dead."""
        from nomarr.services.health_monitor_svc import (
            HealthMonitorConfig,
            HealthMonitorService,
            _ComponentState,
        )

        monitor = HealthMonitorService(cfg=HealthMonitorConfig(), db=None)
        mock_handler = MagicMock()

        state = _ComponentState(
            handler=mock_handler,
            pipe_conn=MagicMock(),
            policy=ComponentPolicy(),
            status="healthy",
        )
        monitor._components["worker:tag:0"] = state

        monitor._handle_pipe_closed("worker:tag:0")

        assert monitor.get_status("worker:tag:0") == "dead"
        mock_handler.on_status_change.assert_called_once()


@pytest.mark.spec("20261221-102010-busy-workers-log-one-info-progress-line-per-minute")
@pytest.mark.unit
def test_busy_workers_report_progress_once_a_minute(caplog) -> None:
    """Per-song lines are DEBUG, so a busy worker writes one INFO progress line per minute."""
    import logging
    from unittest.mock import patch

    from nomarr.services.workers import discovery_worker

    clock = iter([0.0, 10.0, 30.0, 61.0, 62.0])
    with patch.object(discovery_worker, "internal_s", lambda: type("S", (), {"value": next(clock)})()):
        progress = discovery_worker._ProgressLog("worker:tag:0")
        with caplog.at_level(logging.INFO, logger=discovery_worker.logger.name):
            progress.song_done(1)
            progress.song_failed()
            progress.song_done(2)
            progress.song_done(3)
    lines = [r.getMessage() for r in caplog.records]
    assert lines == ["[worker:tag:0] 3 songs in the last 61s (0.05/s, 20.33s each), 1 failed; 3 since start"]
