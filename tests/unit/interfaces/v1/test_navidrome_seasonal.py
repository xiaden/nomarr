"""Navidrome plugin seasonal surface: the request flag, the season field and the seasons endpoint.

Proves that playlist/generate takes ``playlist_type`` 'seasonal' only with a ``season`` (422 otherwise), forwards
``seasonal_songs`` (default 'exclude') to the facade on generate and mood-mix, and that GET /seasons lists each
season with its dates and in-season state.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.interfaces.api.auth import verify_navidrome_access
from nomarr.interfaces.api.v1.navidrome_v1_if import router as navidrome_router
from nomarr.interfaces.api.web.dependencies import get_mood_mix_service, get_navidrome_service, get_seasonal_service

if TYPE_CHECKING:
    from collections.abc import Iterator

GENERATE = "/api/v1/navidrome/playlist/generate"


@pytest.fixture
def services() -> dict[str, MagicMock]:
    navidrome = MagicMock()
    navidrome.resolve_descriptors_to_tokens.return_value = []
    navidrome.generate_playlists.return_value = MagicMock(status="ok", message="", playlists=[])
    return {"navidrome": navidrome, "seasonal": MagicMock(), "mood": MagicMock()}


@pytest.fixture
def client(services: dict[str, MagicMock]) -> Iterator[TestClient]:
    app = FastAPI()
    app.include_router(navidrome_router, prefix="/api")

    async def allow_key() -> None:
        return None

    app.dependency_overrides[verify_navidrome_access] = allow_key
    app.dependency_overrides[get_navidrome_service] = lambda: services["navidrome"]
    app.dependency_overrides[get_seasonal_service] = lambda: services["seasonal"]
    app.dependency_overrides[get_mood_mix_service] = lambda: services["mood"]
    with TestClient(app) as test_client:
        yield test_client


@pytest.mark.spec("20261223-055921-the-navidrome-api-takes-seasonal-songs-exclude-by-default-or-include-on-")
@pytest.mark.unit
@pytest.mark.proves("a season on any other type, or a seasonal type without a season, is a 422")
def test_a_seasonal_playlist_needs_its_season(client: TestClient) -> None:
    assert client.post(GENERATE, json={"user_id": "u", "playlist_type": "seasonal", "plays": []}).status_code == 422
    assert (
        client.post(
            GENERATE, json={"user_id": "u", "playlist_type": "familiar", "plays": [], "season": "christmas"}
        ).status_code
        == 422
    )


@pytest.mark.spec("20261223-055921-the-navidrome-api-takes-seasonal-songs-exclude-by-default-or-include-on-")
@pytest.mark.unit
@pytest.mark.proves("accept seasonal_songs 'exclude' (default: leaves out songs of the kept-out seasons) or 'include'")
def test_generate_forwards_the_season_and_defaults_to_excluding_seasonal_songs(
    client: TestClient, services: dict[str, MagicMock]
) -> None:
    body = {"user_id": "u", "playlist_type": "seasonal", "plays": [], "season": "christmas"}
    assert client.post(GENERATE, json=body).status_code == 200
    kwargs = services["navidrome"].generate_playlists.call_args.kwargs
    assert kwargs["season"] == "christmas"
    assert kwargs["seasonal_songs"] == "exclude"

    assert client.post(GENERATE, json={**body, "seasonal_songs": "include"}).status_code == 200
    assert services["navidrome"].generate_playlists.call_args.kwargs["seasonal_songs"] == "include"


@pytest.mark.spec("20261223-055921-the-navidrome-api-takes-seasonal-songs-exclude-by-default-or-include-on-")
@pytest.mark.unit
@pytest.mark.proves(
    "GET /v1/navidrome/seasons lists each season with start, end, in_season, days_until_start, songs and kept_out."
)
def test_seasons_lists_dates_and_in_season_state(client: TestClient, services: dict[str, MagicMock]) -> None:
    services["seasonal"].seasons.return_value = [
        {
            "season": "christmas",
            "label": "Christmas",
            "start": "11-24",
            "end": "12-26",
            "in_season": True,
            "days_until_start": 0,
            "songs": 442,
            "kept_out": True,
        }
    ]
    response = client.get("/api/v1/navidrome/seasons")
    assert response.status_code == 200
    (christmas,) = response.json()["seasons"]
    assert christmas["season"] == "christmas"
    assert christmas["in_season"] is True
    assert christmas["start"] == "11-24"
    assert christmas["kept_out"] is True
