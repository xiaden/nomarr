"""POST /api/web/research/clear clears every research experiment through its owner."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web.dependencies import get_compare_service, get_duel_service, get_mood_duel_service
from nomarr.interfaces.api.web.research_if import router

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture
def services() -> dict[str, MagicMock]:
    return {"compare": MagicMock(), "duels": MagicMock(), "moods": MagicMock()}


@pytest.fixture
def client(services: dict[str, MagicMock]) -> Iterator[TestClient]:
    app = FastAPI()
    app.include_router(router, prefix="/api/web")
    app.dependency_overrides[verify_session] = lambda: None
    app.dependency_overrides[get_compare_service] = lambda: services["compare"]
    app.dependency_overrides[get_duel_service] = lambda: services["duels"]
    app.dependency_overrides[get_mood_duel_service] = lambda: services["moods"]
    with TestClient(app) as test_client:
        yield test_client


@pytest.mark.spec("20261221-145533-clearing-research-deletes-every-experiment-its-votes-and-its-history-and")
@pytest.mark.unit
@pytest.mark.proves(
    "deletes the Compare, Duels and Moods experiments with their votes, results and history, and answers 204."
)
def test_clearing_research_clears_compare_duels_and_moods(client: TestClient, services: dict[str, MagicMock]) -> None:
    """See the record this names."""
    response = client.post("/api/web/research/clear")

    assert response.status_code == 204
    for service in services.values():
        service.clear.assert_called_once_with()
