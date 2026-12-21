from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.helpers.dto.info_dto import LibraryPipelineInfo, WorkStatusResult
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web.dependencies import get_library_service, get_ml_service, get_tagging_service
from nomarr.interfaces.api.web.ml_if import router as ml_router

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture
def mock_library_service() -> MagicMock:
    """Provide a mocked library service dependency."""
    return MagicMock()


@pytest.fixture
def mock_ml_service() -> MagicMock:
    """Provide a mocked ML service dependency."""
    return MagicMock()


@pytest.fixture
def mock_tagging_service() -> MagicMock:
    """Provide a mocked tagging service dependency."""
    return MagicMock()


@pytest.fixture
def app(
    mock_library_service: MagicMock,
    mock_ml_service: MagicMock,
    mock_tagging_service: MagicMock,
) -> Iterator[FastAPI]:
    """Build a minimal FastAPI app for ML endpoints."""
    test_app = FastAPI()
    test_app.include_router(ml_router, prefix="/api/web")

    async def allow_session() -> None:
        return None

    test_app.dependency_overrides[verify_session] = allow_session
    test_app.dependency_overrides[get_library_service] = lambda: mock_library_service
    test_app.dependency_overrides[get_ml_service] = lambda: mock_ml_service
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
class TestMlIfRoutes:
    """Tests for the renamed machine-learning routes."""

    @pytest.mark.spec("20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa")
    def test_work_status_projects_normalized_status_at_http_boundary(
        self,
        client: TestClient,
        mock_library_service: MagicMock,
        mock_tagging_service: MagicMock,
    ) -> None:
        """The real /work-status endpoint serialises write_outcome from the DTO."""
        mock_library_service.get_work_status.return_value = WorkStatusResult(
            is_scanning=False,
            scanning_libraries=[],
            pipeline_libraries=[
                LibraryPipelineInfo(
                    library_id="Rock Library",
                    name="Rock Library",
                    state="write_ready",
                    library_auto_write=False,
                    write_outcome="partial",
                    scan_state="scanned",
                    hydration_state="hydrated",
                    hydration_count=7,
                    tag_write_state="not_written",
                    requested_mode="files",
                    selected_run_counts={"selected": 3, "processed": 2, "remaining": 1},
                    outcome="partial",
                    evidence_class="fingerprint_different",
                    resumable=True,
                    recovery_action="manual_reconciliation",
                    message_code="modified_external",
                ),
            ],
            is_processing=False,
            pending_files=0,
            processed_files=0,
            total_files=0,
            files_per_minute=0.0,
            estimated_minutes_remaining=None,
            is_busy=False,
        )

        response = client.get("/api/web/machine-learning/work-status")

        assert response.status_code == 200
        assert response.json()["pipeline_libraries"] == [
            {
                "library_id": "Rock Library",
                "name": "Rock Library",
                "state": "write_ready",
                "library_auto_write": False,
                "write_outcome": "partial",
                "scan_state": "scanned",
                "hydration_state": "hydrated",
                "hydration_count": 7,
                "tag_write_state": "not_written",
                "requested_mode": "files",
                "selected_run_counts": {"selected": 3, "processed": 2, "remaining": 1},
                "outcome": "partial",
                "evidence_class": "fingerprint_different",
                "resumable": True,
                "recovery_action": "manual_reconciliation",
                "message_code": "modified_external",
            },
        ]
        mock_library_service.get_work_status.assert_called_once_with(tagging_service=mock_tagging_service)


# ---------------------------------------------------------------------------
# Section thresholds (Research -> Advanced)
#
# Spec (the maintainer, 2026-11-16): measured defaults, editable per backbone; a bad value or an unknown
# backbone is refused with a clear status, and every answer is the full list.
# ---------------------------------------------------------------------------

_SECTION_LIST = {
    "backbones": [
        {"backbone": "effnet", "threshold": 0.6, "default": 0.6, "is_default": True},
        {"backbone": "musicnn", "threshold": 0.45, "default": 0.55, "is_default": False},
    ],
    "minimum": 0.3,
    "maximum": 1.5,
}


@pytest.mark.spec("20261221-073411-the-web-api-lists-section-thresholds-with-defaults-and-range-and-answers")
@pytest.mark.unit
def test_section_thresholds_are_listed_with_defaults_and_range(app: FastAPI, mock_ml_service: MagicMock) -> None:
    mock_ml_service.list_section_thresholds.return_value = _SECTION_LIST
    response = TestClient(app).get("/api/web/machine-learning/section-thresholds")
    assert response.status_code == 200
    assert response.json() == _SECTION_LIST


@pytest.mark.spec("20261221-073411-the-web-api-lists-section-thresholds-with-defaults-and-range-and-answers")
@pytest.mark.unit
def test_setting_and_resetting_a_section_threshold(app: FastAPI, mock_ml_service: MagicMock) -> None:
    mock_ml_service.list_section_thresholds.return_value = _SECTION_LIST
    client = TestClient(app)

    put = client.put("/api/web/machine-learning/section-thresholds/musicnn", json={"threshold": 0.45})
    assert put.status_code == 200
    mock_ml_service.set_section_threshold.assert_called_with("musicnn", 0.45)

    reset = client.delete("/api/web/machine-learning/section-thresholds/musicnn")
    assert reset.status_code == 200
    mock_ml_service.set_section_threshold.assert_called_with("musicnn", None)


@pytest.mark.spec("20261221-073411-the-web-api-lists-section-thresholds-with-defaults-and-range-and-answers")
@pytest.mark.unit
@pytest.mark.parametrize(("error", "status"), [(ValueError("out of range"), 422), (LookupError("Unknown"), 404)])
def test_a_refused_section_threshold_says_why(
    app: FastAPI, mock_ml_service: MagicMock, error: Exception, status: int
) -> None:
    mock_ml_service.set_section_threshold.side_effect = error
    response = TestClient(app).put("/api/web/machine-learning/section-thresholds/effnet", json={"threshold": 9})
    assert response.status_code == status


@pytest.mark.spec("20261221-073411-saving-a-section-threshold-stores-one-backbone-and-refuses-out-of-range-")
@pytest.mark.unit
@pytest.mark.parametrize("value", [True, "0.6"])
def test_a_section_threshold_that_is_not_a_number_is_refused_over_http(
    app: FastAPI, mock_ml_service: MagicMock, value: object
) -> None:
    response = TestClient(app).put("/api/web/machine-learning/section-thresholds/effnet", json={"threshold": value})
    assert response.status_code == 422
    mock_ml_service.set_section_threshold.assert_not_called()
