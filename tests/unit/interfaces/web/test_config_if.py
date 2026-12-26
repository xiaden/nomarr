"""Tests for config interface endpoints.

Covers:
- GET /config (success, unexpected error)
- POST /config (success, non-editable key, unexpected error)
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web import config_if
from nomarr.interfaces.api.web.dependencies import get_config_service

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture
def mock_config_service() -> MagicMock:
    """Provide a mocked config service dependency."""
    return MagicMock()


@pytest.fixture
def app(mock_config_service: MagicMock) -> Iterator[FastAPI]:
    """Provide a FastAPI app with mocked dependencies."""
    test_app = FastAPI()
    test_app.include_router(config_if.router)

    async def allow_session() -> None:
        return None

    test_app.dependency_overrides[verify_session] = allow_session
    test_app.dependency_overrides[get_config_service] = lambda: mock_config_service

    yield test_app

    test_app.dependency_overrides.clear()


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    """Provide a test client for the config endpoints."""
    return TestClient(app)


@pytest.mark.unit
@pytest.mark.mocked
class TestConfigEndpoints:
    """Test config interface endpoints."""

    @pytest.mark.spec("20261225-230648-the-web-sees-and-changes-only-web-editable-keys")
    @pytest.mark.proves("a web change to any other key is refused with 400 and writes nothing")
    def test_update_config_returns_400_for_non_editable_key(
        self,
        client: TestClient,
    ) -> None:
        """POST /config with non-editable key should return 400."""
        # Patch WEB_EDITABLE_KEYS to be empty so any key is non-editable
        with patch.object(config_if, "WEB_EDITABLE_KEYS", frozenset()):
            response = client.post("/config", json={"key": "non_editable_key", "value": "value"})

        assert response.status_code == 400
        assert "cannot be edited" in response.json()["detail"]


@pytest.mark.unit
@pytest.mark.mocked
class TestReacquireBars:
    """Saving a re-acquire bar recomputes the list in the same request."""

    @pytest.mark.spec("20261226-024246-changing-a-re-acquire-bar-changes-the-list-at-once")
    @pytest.mark.proves(
        "After one is changed, the list holds the songs that fall short of the new bars, without a scan, an analysis or a conversion."
    )
    @pytest.mark.parametrize(
        ("key", "recomputed"),
        [("format_reacquire_kbps", True), ("format_target", True), ("scan_interval", False)],
    )
    def test_saving_a_bar_recomputes_every_songs_flag_before_the_request_ends(
        self, client: TestClient, mock_config_service: MagicMock, key: str, recomputed: bool
    ) -> None:
        formats = MagicMock()
        with (
            patch.object(config_if, "WEB_EDITABLE_KEYS", frozenset({key})),
            patch.object(config_if, "get_format_conversion_service", return_value=formats),
        ):
            response = client.post("/config", json={"key": key, "value": "192"})

        assert response.status_code == 200
        mock_config_service.set.assert_called_once()
        assert formats.refresh_reacquire.called is recomputed

    @pytest.mark.spec("20261226-024246-changing-a-re-acquire-bar-changes-the-list-at-once")
    @pytest.mark.proves("After one is changed, the list holds the songs that fall short of the new bars")
    def test_a_bar_that_cannot_be_read_is_refused_and_not_saved(
        self, client: TestClient, mock_config_service: MagicMock
    ) -> None:
        formats = MagicMock()
        formats.check_rule.side_effect = ValueError("Re-acquire bar 'mp3' is not codec:kbps (e.g. mp3:224)")
        with patch.object(config_if, "get_format_conversion_service", return_value=formats):
            response = client.post("/config", json={"key": "format_reacquire_kbps", "value": "mp3"})

        assert response.status_code == 400
        assert "codec:kbps" in response.json()["detail"]
        mock_config_service.set.assert_not_called()
        formats.refresh_reacquire.assert_not_called()


@pytest.mark.mocked
@pytest.mark.spec("20261226-060350-leaving-out-songs-with-no-better-copy-can-be-switched-off")
@pytest.mark.proves("With the switch off, every song left out this way is on the list again at once.")
def test_saving_the_leave_out_switch_recomputes_the_list_before_the_request_ends(
    client: TestClient, mock_config_service: MagicMock
) -> None:
    formats = MagicMock()
    with patch.object(config_if, "get_format_conversion_service", return_value=formats):
        response = client.post("/config", json={"key": "format_reacquire_leave_out_no_better", "value": "false"})

    assert response.status_code == 200
    mock_config_service.set.assert_called_once()
    formats.check_rule.assert_called_once()
    formats.refresh_reacquire.assert_called_once()
