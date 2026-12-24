"""Tests for the calibration web interface (``nomarr.interfaces.api.web.calibration_if``).

Focus: the flat histogram projection contract —
``GET /calibration/histogram`` must expose a flat ``CalibrationHistogramItem``
per calibration state with the required fields
(``model_key``/``head_name``/``label``/``histogram_bins``/``p5``/``p95``/``n``/
``histogram_spec``) and must NOT leak the domain ``CalibrationState`` object, a
storage row id, or any storage envelope.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web.calibration_if import router as calibration_router
from nomarr.interfaces.api.web.dependencies import get_calibration_service, get_tagging_service

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture
def mock_calibration_service() -> MagicMock:
    """Provide a mocked calibration service dependency."""
    return MagicMock()


@pytest.fixture
def mock_tagging_service() -> MagicMock:
    """Provide a mocked tagging service dependency."""
    return MagicMock()


@pytest.fixture
def app(
    mock_calibration_service: MagicMock,
    mock_tagging_service: MagicMock,
) -> Iterator[FastAPI]:
    """Build a minimal FastAPI app for calibration endpoints."""
    test_app = FastAPI()
    test_app.include_router(calibration_router, prefix="/api/web")

    async def allow_session() -> None:
        return None

    test_app.dependency_overrides[verify_session] = allow_session
    test_app.dependency_overrides[get_calibration_service] = lambda: mock_calibration_service
    test_app.dependency_overrides[get_tagging_service] = lambda: mock_tagging_service

    yield test_app

    test_app.dependency_overrides.clear()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """Create a TestClient for the minimal app."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.mark.unit
@pytest.mark.mocked
class TestApplyCalibrationStatus:
    """``GET /calibration/apply/status`` nullable apply lifecycle snapshot."""

    @pytest.mark.spec("20261224-131634-a-calibration-ends-applied-to-every-waiting-song-or-is-shown-as-failed")
    @pytest.mark.proves("Home shows it as failed with the reason")
    def test_failed_apply_projects_error_without_result(
        self,
        client: TestClient,
        mock_tagging_service: MagicMock,
    ) -> None:
        """A failed apply projects ``error`` while ``result`` stays null."""
        mock_tagging_service.get_apply_combined_status.return_value = {
            "status": "failed",
            "result": None,
            "error": "boom",
            "total_files": 0,
            "completed_files": 0,
            "current_file": None,
            "is_running": False,
        }

        resp = client.get("/api/web/calibration/apply/status")

        assert resp.json()["status"] == "failed"
        assert resp.json()["error"] == "boom"
        assert resp.json()["result"] is None


@pytest.mark.unit
@pytest.mark.mocked
class TestCalibrationBackgroundStart:
    """``POST /calibration/apply/start`` and ``/histogram/start``."""

    @pytest.mark.spec("20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work")
    @pytest.mark.proves("only one run of it goes on at a time")
    def test_apply_start_returns_already_running(
        self,
        client: TestClient,
        mock_tagging_service: MagicMock,
    ) -> None:
        """A running apply returns the already_running envelope without a second start."""
        mock_tagging_service.is_apply_running.return_value = True

        resp = client.post("/api/web/calibration/apply/start")

        assert resp.status_code == 200
        assert resp.json() == {"status": "already_running", "message": "Calibration apply already in progress"}
        mock_tagging_service.start_apply_calibration_background.assert_not_called()
