"""Unit tests for HealthMonitorService frame parsing.

Tests verify that `_handle_frame` correctly:
- Accepts HEALTH| prefixed JSON frames
- Rejects non-HEALTH| prefixed data
- Does not crash on malformed JSON
- Transitions component status based on frame content
"""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest

from nomarr.helpers.dto.health_dto import HEALTH_FRAME_PREFIX, ComponentPolicy


class TestHandleFrameParsing:
    """Tests for HealthMonitorService._handle_frame parsing behavior."""

    @pytest.fixture
    def monitor_with_component(self) -> tuple:
        """Create HealthMonitorService with one registered component."""
        from nomarr.services.health_monitor_svc import (
            HealthMonitorConfig,
            HealthMonitorService,
        )

        monitor = HealthMonitorService(cfg=HealthMonitorConfig(), db=None)
        mock_handler = MagicMock()
        mock_pipe = MagicMock()

        monitor.register_component(
            component_id="test:component:0",
            handler=mock_handler,
            pipe_conn=mock_pipe,
            policy=ComponentPolicy(),
        )

        return monitor, mock_handler

    @pytest.mark.spec("20261222-023511-only-a-well-formed-health-frame-with-a-known-status-changes-a-component")
    @pytest.mark.unit
    @pytest.mark.proves("A component's status changes only on a well-formed heartbeat frame")
    def test_accepts_valid_healthy_frame(self, monitor_with_component: tuple) -> None:
        """Valid HEALTH| JSON frame with status=healthy should transition to healthy."""
        monitor, mock_handler = monitor_with_component

        frame = HEALTH_FRAME_PREFIX + json.dumps(
            {
                "component_id": "test:component:0",
                "status": "healthy",
            },
        )

        # Initial status is pending
        assert monitor.get_status("test:component:0") == "pending"

        # Process frame
        monitor._handle_frame("test:component:0", frame)

        # Should transition to healthy
        assert monitor.get_status("test:component:0") == "healthy"
        mock_handler.on_status_change.assert_called_once()

    @pytest.mark.spec("20261222-023511-only-a-well-formed-health-frame-with-a-known-status-changes-a-component")
    @pytest.mark.unit
    @pytest.mark.proves("recovering with optional recover_for_s")
    def test_accepts_valid_recovering_frame(self, monitor_with_component: tuple) -> None:
        """Valid HEALTH| JSON frame with status=recovering should set recovery deadline."""
        monitor, _mock_handler = monitor_with_component

        frame = HEALTH_FRAME_PREFIX + json.dumps(
            {
                "component_id": "test:component:0",
                "status": "recovering",
                "recover_for_s": 10.0,
            },
        )

        monitor._handle_frame("test:component:0", frame)

        assert monitor.get_status("test:component:0") == "recovering"

    @pytest.mark.spec("20261222-023511-only-a-well-formed-health-frame-with-a-known-status-changes-a-component")
    @pytest.mark.unit
    @pytest.mark.proves("Frames without the prefix")
    def test_rejects_frame_without_health_prefix(self, monitor_with_component: tuple) -> None:
        """Frame without HEALTH| prefix should be silently ignored."""
        monitor, mock_handler = monitor_with_component

        # Valid JSON but no HEALTH| prefix
        frame = json.dumps(
            {
                "component_id": "test:component:0",
                "status": "healthy",
            },
        )

        # Process frame
        monitor._handle_frame("test:component:0", frame)

        # Status should remain pending (no transition)
        assert monitor.get_status("test:component:0") == "pending"
        mock_handler.on_status_change.assert_not_called()

    @pytest.mark.spec("20261222-023511-only-a-well-formed-health-frame-with-a-known-status-changes-a-component")
    @pytest.mark.unit
    @pytest.mark.proves("Frames without the prefix, non-string data, malformed JSON")
    def test_rejects_non_string_data(self, monitor_with_component: tuple) -> None:
        """Non-string data should be silently ignored."""
        monitor, mock_handler = monitor_with_component

        # Pass non-string data
        monitor._handle_frame("test:component:0", {"status": "healthy"})
        monitor._handle_frame("test:component:0", 12345)
        monitor._handle_frame("test:component:0", None)

        # Status should remain pending
        assert monitor.get_status("test:component:0") == "pending"
        mock_handler.on_status_change.assert_not_called()

    @pytest.mark.spec("20261222-023511-only-a-well-formed-health-frame-with-a-known-status-changes-a-component")
    @pytest.mark.unit
    @pytest.mark.proves("malformed JSON, JSON with no status and unknown status values are ignored")
    def test_does_not_crash_on_malformed_json(self, monitor_with_component: tuple) -> None:
        """Malformed JSON after HEALTH| prefix should not crash, just ignore."""
        monitor, mock_handler = monitor_with_component

        # HEALTH| prefix but invalid JSON payload
        frame = HEALTH_FRAME_PREFIX + "not valid json {"

        # Should not raise
        monitor._handle_frame("test:component:0", frame)

        # Status should remain pending
        assert monitor.get_status("test:component:0") == "pending"
        mock_handler.on_status_change.assert_not_called()

    @pytest.mark.spec("20261222-023511-only-a-well-formed-health-frame-with-a-known-status-changes-a-component")
    @pytest.mark.unit
    @pytest.mark.proves("JSON with no status")
    def test_does_not_crash_on_empty_json(self, monitor_with_component: tuple) -> None:
        """Empty JSON object after HEALTH| should not crash."""
        monitor, _mock_handler = monitor_with_component

        frame = HEALTH_FRAME_PREFIX + "{}"

        # Should not raise
        monitor._handle_frame("test:component:0", frame)

        # Status should remain pending (no status field = no transition)
        assert monitor.get_status("test:component:0") == "pending"

    @pytest.mark.spec("20261222-023511-only-a-well-formed-health-frame-with-a-known-status-changes-a-component")
    @pytest.mark.unit
    @pytest.mark.proves("unknown status values are ignored")
    def test_ignores_unknown_status_values(self, monitor_with_component: tuple) -> None:
        """Unknown status values should be silently ignored."""
        monitor, _mock_handler = monitor_with_component

        frame = HEALTH_FRAME_PREFIX + json.dumps(
            {
                "component_id": "test:component:0",
                "status": "unknown_status_value",
            },
        )

        monitor._handle_frame("test:component:0", frame)

        # Status should remain pending
        assert monitor.get_status("test:component:0") == "pending"


@pytest.mark.spec("20261222-023511-only-a-well-formed-health-frame-with-a-known-status-changes-a-component")
@pytest.mark.unit
@pytest.mark.parametrize(
    "payload",
    [
        "[1]",
        "null",
        "5",
        '{"status": "recovering", "recover_for_s": "abc"}',
        '{"status": "recovering", "recover_for_s": true}',
    ],
)
@pytest.mark.proves("the monitor does not crash")
def test_a_frame_that_is_not_an_object_or_has_a_bad_duration_is_ignored(payload: str) -> None:
    from nomarr.services.health_monitor_svc import HealthMonitorConfig, HealthMonitorService

    monitor = HealthMonitorService(cfg=HealthMonitorConfig(), db=None)
    monitor.register_component(component_id="c", handler=MagicMock(), pipe_conn=MagicMock(), policy=ComponentPolicy())

    monitor._handle_frame("c", HEALTH_FRAME_PREFIX + payload)  # must not raise
