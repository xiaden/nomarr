from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web.dependencies import get_library_service, get_pipeline_service
from nomarr.interfaces.api.web.library_if import router as library_router

if TYPE_CHECKING:
    from collections.abc import Iterator


def make_library(*, auto_write: bool, name: str = "Test Library") -> Library:
    """Build a domain ``Library`` fixture for interface tests (natural identity)."""
    return Library(
        name=name,
        root_path="D:/Music/Test",
        is_enabled=True,
        watch_mode="off",
        file_write_mode="full",
        library_auto_write=auto_write,
    )


@pytest.fixture
def mock_library_service() -> MagicMock:
    """Provide a mocked library service dependency."""
    return MagicMock()


@pytest.fixture
def mock_pipeline_service() -> MagicMock:
    """Provide a mocked pipeline service dependency."""
    return MagicMock()


@pytest.fixture
def app(
    mock_library_service: MagicMock,
    mock_pipeline_service: MagicMock,
) -> Iterator[FastAPI]:
    """Build a minimal FastAPI app for the library update endpoint."""
    test_app = FastAPI()
    test_app.include_router(library_router, prefix="/api/web")

    async def allow_session() -> None:
        return None

    test_app.dependency_overrides[verify_session] = allow_session
    test_app.dependency_overrides[get_library_service] = lambda: mock_library_service
    test_app.dependency_overrides[get_pipeline_service] = lambda: mock_pipeline_service

    yield test_app

    test_app.dependency_overrides.clear()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """Create a TestClient for the minimal app."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.mark.unit
@pytest.mark.mocked
class TestLibraryAutoWriteToggle:
    """Tests for reactive pipeline behavior when library_auto_write changes."""

    @pytest.mark.spec("20261221-073410-changing-a-library-s-auto-write-setting-reacts-only-to-a-real-change")
    @pytest.mark.proves("from off to on, the write pipeline is told to start writing for that library immediately")
    def test_enabling_auto_write_dispatches_write_when_write_ready(
        self,
        client: TestClient,
        mock_library_service: MagicMock,
        mock_pipeline_service: MagicMock,
    ) -> None:
        """Enabling auto-write should start writing immediately from write_ready."""
        old_library = make_library(auto_write=False)
        new_library = make_library(auto_write=True)
        mock_library_service.get_library_by_name.return_value = old_library
        mock_library_service.get_library = MagicMock(return_value=old_library)
        mock_library_service.update_library = MagicMock(return_value=new_library)
        mock_pipeline_service.get_pipeline_status.return_value = MagicMock(tag_write_state="not_written")

        response = client.patch(
            "/api/web/library/Test%20Library",
            json={"library_auto_write": True},
        )

        assert response.status_code == 200
        mock_library_service.get_library_by_name.assert_called_once_with("Test Library")
        mock_library_service.get_library.assert_called_once_with(old_library)
        mock_pipeline_service.get_pipeline_status.assert_called_once_with(new_library)
        mock_pipeline_service.handle_auto_write_enabled.assert_called_once_with(new_library)
        mock_pipeline_service.handle_auto_write_disabled.assert_not_called()

    @pytest.mark.spec("20261221-073410-changing-a-library-s-auto-write-setting-reacts-only-to-a-real-change")
    @pytest.mark.proves("from on to off, a write in progress is asked to cancel")
    def test_disabling_auto_write_stops_write_when_currently_writing(
        self,
        client: TestClient,
        mock_library_service: MagicMock,
        mock_pipeline_service: MagicMock,
    ) -> None:
        """Disabling auto-write mid-write should request cancellation."""
        old_library = make_library(auto_write=True)
        new_library = make_library(auto_write=False)
        mock_library_service.get_library_by_name.return_value = old_library
        mock_library_service.get_library = MagicMock(return_value=old_library)
        mock_library_service.update_library = MagicMock(return_value=new_library)
        mock_pipeline_service.get_pipeline_status.return_value = MagicMock(tag_write_state="writing")

        response = client.patch(
            "/api/web/library/Test%20Library",
            json={"library_auto_write": False},
        )

        assert response.status_code == 200
        mock_library_service.get_library_by_name.assert_called_once_with("Test Library")
        mock_pipeline_service.get_pipeline_status.assert_called_once_with(new_library)
        mock_pipeline_service.handle_auto_write_disabled.assert_called_once_with(new_library)
        mock_pipeline_service.handle_auto_write_enabled.assert_not_called()

    @pytest.mark.spec("20261221-073410-changing-a-library-s-auto-write-setting-reacts-only-to-a-real-change")
    @pytest.mark.proves("Updates that do not change auto-write (rename, other fields) never touch the write pipeline")
    def test_updating_other_library_fields_does_not_trigger_pipeline_calls(
        self,
        client: TestClient,
        mock_library_service: MagicMock,
        mock_pipeline_service: MagicMock,
    ) -> None:
        """PATCH requests that do not touch auto-write should not trigger pipeline behavior."""
        current_library = make_library(auto_write=False)
        mock_library_service.get_library_by_name.return_value = current_library
        mock_library_service.update_library = MagicMock(
            return_value=make_library(auto_write=False, name="Renamed Library")
        )

        response = client.patch(
            "/api/web/library/Test%20Library",
            json={"name": "Renamed Library"},
        )

        assert response.status_code == 200
        mock_library_service.get_library_by_name.assert_called_once_with("Test Library")
        mock_library_service.get_library.assert_not_called()
        mock_pipeline_service.get_pipeline_status.assert_not_called()
        mock_pipeline_service.handle_auto_write_enabled.assert_not_called()
        mock_pipeline_service.handle_auto_write_disabled.assert_not_called()


@pytest.mark.unit
@pytest.mark.mocked
@pytest.mark.spec("20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ")
@pytest.mark.proves("a conflicting request is answered with a conflict and the current detail")
def test_a_refused_library_update_answers_the_conflict_not_a_bad_request(
    client: TestClient, mock_library_service: MagicMock
) -> None:
    """A change refused because a scan or write runs is a 409 with the current state."""
    from nomarr.helpers.exceptions import LibraryOperationConflict

    mock_library_service.get_library_by_name.return_value = make_library(auto_write=False)
    mock_library_service.update_library = MagicMock(
        side_effect=LibraryOperationConflict("root_path", scan_state="scanning", tag_write_state="not_written")
    )

    response = client.patch("/api/web/library/Test%20Library", json={"root_path": "other"})

    assert response.status_code == 409
    assert response.json()["detail"]["scan_state"] == "scanning"
