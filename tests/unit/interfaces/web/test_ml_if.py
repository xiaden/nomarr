from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.helpers.dataclasses.ml_model_output_dataclass import ModelOutput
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

    def test_work_status_is_reachable_at_machine_learning_prefix(
        self,
        client: TestClient,
        mock_library_service: MagicMock,
        mock_tagging_service: MagicMock,
    ) -> None:
        """The work-status endpoint should be reachable under /machine-learning."""
        mock_library_service.get_work_status.return_value = WorkStatusResult(
            is_scanning=False,
            scanning_libraries=[],
            pipeline_libraries=[],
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
        assert response.json() == {
            "is_scanning": False,
            "scanning_libraries": [],
            "pipeline_libraries": [],
            "is_processing": False,
            "pending_files": 0,
            "processed_files": 0,
            "total_files": 0,
            "files_per_minute": 0.0,
            "estimated_minutes_remaining": None,
            "is_busy": False,
        }
        mock_library_service.get_work_status.assert_called_once_with(tagging_service=mock_tagging_service)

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

    def test_recent_activity_is_reachable_at_machine_learning_prefix(
        self,
        client: TestClient,
        mock_library_service: MagicMock,
    ) -> None:
        """The recent-activity endpoint should be reachable under /machine-learning."""
        mock_library_service.get_recently_processed.return_value = [
            {
                "file_id": f"{'songs'}/1",
                "path": "Music/Test Song.flac",
                "title": "Test Song",
                "artist": "Test Artist",
                "album": "Test Album",
                "activity_at": 1_712_345_678,
                "activity_event": "scanned",
            },
        ]

        response = client.get("/api/web/machine-learning/recent-activity")

        assert response.status_code == 200
        assert response.json() == {
            "files": [
                {
                    "file_id": f"{'songs'}/1",
                    "path": "Music/Test Song.flac",
                    "title": "Test Song",
                    "artist": "Test Artist",
                    "album": "Test Album",
                    "activity_at": 1_712_345_678,
                    "activity_event": "scanned",
                },
            ],
        }
        mock_library_service.get_recently_processed.assert_called_once_with(limit=20, library=None)

    def test_list_models_is_reachable_at_machine_learning_prefix(
        self,
        client: TestClient,
        mock_ml_service: MagicMock,
    ) -> None:
        """The model listing endpoint should be reachable under /machine-learning."""
        mock_ml_service.list_all_models.return_value = []

        response = client.get("/api/web/machine-learning/model")

        assert response.status_code == 200
        assert response.json() == []
        mock_ml_service.list_all_models.assert_called_once_with()


@pytest.mark.unit
@pytest.mark.mocked
class TestMlIfModelOutputRoutes:
    """Tests for model-output routes that thread model_id."""

    def test_get_model_outputs_delegates_to_service(
        self,
        client: TestClient,
        mock_ml_service: MagicMock,
    ) -> None:
        """GET /model/{model_id}/output passes the hex model id through and serialises outputs."""
        mock_ml_service.get_model_outputs.return_value = [
            ModelOutput(
                output_id="0123456789abcdef",
                output_index=0,
                label="happy",
                fully_labeled=True,
            ),
        ]

        response = client.get("/api/web/machine-learning/model/0123456789abcdef/output")

        assert response.status_code == 200
        assert response.json() == [
            {
                "output_id": "0123456789abcdef",
                "output_index": 0,
                "label": "happy",
                "fully_labeled": True,
            },
        ]
        mock_ml_service.get_model_outputs.assert_called_once_with("0123456789abcdef")

    def test_update_output_label_threads_model_id(
        self,
        client: TestClient,
        mock_ml_service: MagicMock,
    ) -> None:
        """PATCH /model/{model_id}/output/{output_id} passes hex ids through unchanged."""
        response = client.patch(
            "/api/web/machine-learning/model/0123456789abcdef/output/0123456789abcdef",
            json={"label": "happy"},
        )

        assert response.status_code == 200
        assert response.json() == {"status": "updated"}
        mock_ml_service.update_output_label.assert_called_once_with(
            model_id="0123456789abcdef",
            output_id="0123456789abcdef",
            label="happy",
        )

    def test_mark_model_configured_threads_model_id(
        self,
        client: TestClient,
        mock_ml_service: MagicMock,
    ) -> None:
        """POST /model/{model_id}/mark-configured passes the hex model id through."""
        response = client.post(
            "/api/web/machine-learning/model/0123456789abcdef/mark-configured",
            json={"value": True},
        )

        assert response.status_code == 200
        assert response.json() == {"status": "updated", "fully_configured": "true"}
        mock_ml_service.mark_model_configured.assert_called_once_with(model_id="0123456789abcdef", value=True)

    def test_trigger_vram_probe_delegates_to_service(
        self,
        client: TestClient,
        mock_ml_service: MagicMock,
    ) -> None:
        """POST /vram-probe clears VRAM measurements and returns probe_scheduled status."""
        response = client.post("/api/web/machine-learning/vram-probe")

        assert response.status_code == 200
        assert response.json() == {"status": "probe_scheduled"}
        mock_ml_service.clear_vram_measurements.assert_called_once_with()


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


@pytest.mark.unit
def test_section_thresholds_are_listed_with_defaults_and_range(app: FastAPI, mock_ml_service: MagicMock) -> None:
    mock_ml_service.list_section_thresholds.return_value = _SECTION_LIST
    response = TestClient(app).get("/api/web/machine-learning/section-thresholds")
    assert response.status_code == 200
    assert response.json() == _SECTION_LIST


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


@pytest.mark.unit
@pytest.mark.parametrize(("error", "status"), [(ValueError("out of range"), 422), (LookupError("Unknown"), 404)])
def test_a_refused_section_threshold_says_why(
    app: FastAPI, mock_ml_service: MagicMock, error: Exception, status: int
) -> None:
    mock_ml_service.set_section_threshold.side_effect = error
    response = TestClient(app).put("/api/web/machine-learning/section-thresholds/effnet", json={"threshold": 9})
    assert response.status_code == status
