from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web.dependencies import (
    get_config_service,
    get_library_service,
    get_pipeline_service,
    get_vector_maintenance_service,
)
from nomarr.interfaces.api.web.library_if import router as library_router

if TYPE_CHECKING:
    from collections.abc import Iterator


def make_library(*, auto_write: bool = False, name: str = "Test Library") -> Library:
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
def mock_config_service() -> MagicMock:
    """Provide a mocked config service dependency."""
    return MagicMock()


@pytest.fixture
def mock_pipeline_service() -> MagicMock:
    """Provide a mocked pipeline service dependency."""
    return MagicMock()


@pytest.fixture
def mock_vector_maintenance_service() -> MagicMock:
    """Provide a mocked vector maintenance service dependency."""
    return MagicMock()


@pytest.fixture
def app(
    mock_library_service: MagicMock,
    mock_config_service: MagicMock,
    mock_pipeline_service: MagicMock,
    mock_vector_maintenance_service: MagicMock,
) -> Iterator[FastAPI]:
    """Build a minimal FastAPI app for library CRUD endpoints."""
    test_app = FastAPI()
    test_app.include_router(library_router, prefix="/api/web")

    async def allow_session() -> None:
        return None

    test_app.dependency_overrides[verify_session] = allow_session
    test_app.dependency_overrides[get_library_service] = lambda: mock_library_service
    test_app.dependency_overrides[get_config_service] = lambda: mock_config_service
    test_app.dependency_overrides[get_pipeline_service] = lambda: mock_pipeline_service
    test_app.dependency_overrides[get_vector_maintenance_service] = lambda: mock_vector_maintenance_service

    yield test_app

    test_app.dependency_overrides.clear()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """Create a TestClient for the minimal app."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.mark.unit
@pytest.mark.mocked
class TestLibraryCrudEndpoints:
    """Tests for library CRUD and vector endpoints."""

    @pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
    @pytest.mark.proves("Library roots are canonical, disjoint and non-empty")
    def test_create_library_explains_overlapping_roots(
        self,
        client: TestClient,
        mock_library_service: MagicMock,
    ) -> None:
        """When a folder sits inside an existing library the user is told which library, not
        "Invalid library configuration".
        """
        from nomarr.helpers.exceptions import LibraryRootOverlapError

        message = (
            "Library root '/music/sub' overlaps existing library 'Music' at '/music'. Library roots must be disjoint."
        )
        mock_library_service.create_library.side_effect = LibraryRootOverlapError(message)

        response = client.post("/api/web/library", json={"root_path": "/music/sub"})

        assert response.status_code == 400
        assert response.json() == {"detail": message}

    @pytest.mark.spec("20261224-131634-nothing-is-cleared-or-removed-while-work-on-it-is-still-running")
    @pytest.mark.proves("If any of that work does not stop in time the request is refused and nothing is deleted.")
    def test_delete_library_returns_409_when_quiescence_fails(
        self,
        client: TestClient,
        mock_library_service: MagicMock,
    ) -> None:
        """DELETE should return 409 when deletion is rejected due to active work."""
        library = make_library()
        mock_library_service.get_library_by_name.return_value = library
        mock_library_service.delete_library.side_effect = RuntimeError("scan task is still running")

        response = client.delete("/api/web/library/Test%20Library")

        assert response.status_code == 409
        assert response.json() == {"detail": "scan task is still running"}
        mock_library_service.delete_library.assert_called_once_with(library)
