"""Which credentials open the training export."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.interfaces.api import auth
from nomarr.interfaces.api.v1 import export_v1_if
from nomarr.interfaces.api.web.dependencies import get_training_export_service


@pytest.mark.spec("20261225-230618-a-credential-opens-only-the-routes-it-is-meant-for")
@pytest.mark.proves("the API key all integration routes, and a plugin credential the Navidrome ones")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("headers", "status"),
    [({}, 401), ({"Authorization": "Bearer plugin-credential"}, 403), ({"Authorization": "Bearer session"}, 403)],
)
def test_the_export_refuses_everything_but_the_api_key(
    monkeypatch: pytest.MonkeyPatch, headers: dict[str, str], status: int
) -> None:
    keys = MagicMock()
    keys.verify_api_key.return_value = False
    keys.verify_navidrome_client.return_value = True
    keys.validate_session.return_value = True
    monkeypatch.setattr(auth, "get_key_service", lambda: keys)
    export = MagicMock()
    app = FastAPI()
    app.include_router(export_v1_if.router)
    app.dependency_overrides[get_training_export_service] = lambda: export

    assert TestClient(app).get("/v1/export/songs", headers=headers).status_code == status
    export.page.assert_not_called()
