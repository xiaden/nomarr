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


class TestHealthMonitorStatusRegistry:
    """Tests for HealthMonitorService status registry."""

    @pytest.mark.spec("20261222-034755-a-worker-s-reported-health-matches-its-real-state")
    @pytest.mark.proves("dead and failed are final")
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

    @pytest.mark.spec("20261222-034755-a-worker-s-reported-health-matches-its-real-state")
    @pytest.mark.proves("dead and failed are final")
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

    @pytest.mark.spec("20261222-034755-a-worker-s-reported-health-matches-its-real-state")
    @pytest.mark.proves("A worker's reported health matches its real state")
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
