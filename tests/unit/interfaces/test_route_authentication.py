"""Every API route requires authentication unless it is deliberately public."""

from __future__ import annotations

import pytest
from fastapi.routing import APIRoute

# Health checks, login, and the static UI shell are the only unauthenticated routes.
PUBLIC_ROUTES = {
    ("GET", "/info"),
    ("POST", "/api/web/authentication/login"),
    # Authorised by its one-time enrolment code (KeyFacade.enrol_navidrome_client).
    ("POST", "/api/v1/navidrome/enroll"),
    ("GET", "/"),
    ("GET", "/{full_path:path}"),
}


def _dependency_names(dependant: object) -> set[str]:
    names: set[str] = set()
    for dep in getattr(dependant, "dependencies", []):
        names.add(getattr(dep.call, "__name__", ""))
        names |= _dependency_names(dep)
    return names


@pytest.mark.unit
def test_non_public_routes_require_authentication(monkeypatch: pytest.MonkeyPatch) -> None:
    """See the record this names."""
    monkeypatch.setenv("PG_DATABASE_URL", "postgresql+psycopg2://unused:unused@localhost:1/unused")
    from nomarr.interfaces.api.api_app import api_app

    unauthenticated = {
        (method, route.path)
        for route in api_app.routes
        if isinstance(route, APIRoute)
        and not any(name.startswith("verify") for name in _dependency_names(route.dependant))
        for method in route.methods
    }

    assert unauthenticated <= PUBLIC_ROUTES, sorted(unauthenticated - PUBLIC_ROUTES)


@pytest.mark.unit
@pytest.mark.parametrize("field", ["max_songs", "min_songs"])
def test_playlist_sizes_must_be_positive(field: str) -> None:
    """See the record this names."""
    from pydantic import ValidationError

    from nomarr.interfaces.api.v1.navidrome_v1_if import GeneratePlaylistsRequest

    with pytest.raises(ValidationError):
        GeneratePlaylistsRequest(user_id="u", top_plays=[], **{field: 0})


@pytest.mark.unit
def test_openapi_schema_builds(monkeypatch: pytest.MonkeyPatch) -> None:
    """ui/ generates its API types from this schema (ADR-006)."""
    monkeypatch.setenv("PG_DATABASE_URL", "postgresql+psycopg2://unused:unused@localhost:1/unused")
    from nomarr.interfaces.api.api_app import api_app

    api_app.openapi_schema = None
    assert "/api/web/events" in api_app.openapi()["paths"]


@pytest.mark.unit
@pytest.mark.checkout_only
def test_committed_openapi_matches_the_api(monkeypatch: pytest.MonkeyPatch) -> None:
    """The types in ui/ describe the real API. Regenerate with scripts/dump_openapi.py and `npm run api:types
    --prefix ui`.
    """
    import json
    from pathlib import Path

    monkeypatch.setenv("PG_DATABASE_URL", "postgresql+psycopg2://unused:unused@localhost:1/unused")
    from nomarr.interfaces.api.api_app import api_app

    api_app.openapi_schema = None
    committed = json.loads((Path(__file__).resolve().parents[3] / "ui" / "openapi.json").read_text(encoding="utf-8"))
    assert committed == json.loads(json.dumps(api_app.openapi())), (
        "ui/openapi.json is stale: run scripts/dump_openapi.py"
    )


# Spec: /api/v1/info (paths, host, port, worker counts) needs the API key; it is not a public route.
@pytest.mark.unit
def test_v1_info_requires_the_api_key() -> None:
    from fastapi.testclient import TestClient

    from nomarr.interfaces.api.api_app import api_app

    assert TestClient(api_app).get("/api/v1/info").status_code == 401


# Spec: the sixth failed login within a minute gets 429 with Retry-After; a correct password still works
# before that.
@pytest.mark.unit
def test_login_is_throttled_after_five_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi.testclient import TestClient

    from nomarr.helpers.request_throttle import FailureThrottle
    from nomarr.interfaces.api.api_app import api_app
    from nomarr.interfaces.api.web import auth_if

    monkeypatch.setattr(auth_if, "_login_throttle", FailureThrottle(limit=5, window_s=60.0))
    monkeypatch.setattr(auth_if, "get_admin_password_hash", lambda: "hash")
    monkeypatch.setattr(auth_if, "verify_password", lambda password, _hash: password == "right")
    monkeypatch.setattr(auth_if, "create_session", lambda: "token")
    client = TestClient(api_app)
    login = "/api/web/authentication/login"

    statuses = [client.post(login, json={"password": "wrong"}).status_code for _ in range(5)]
    blocked = client.post(login, json={"password": "right"})

    assert statuses == [403] * 5
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0


# Spec: wrong enrolment codes are throttled the same way (5 per minute per client).
@pytest.mark.unit
def test_enrol_is_throttled_after_five_wrong_codes(monkeypatch: pytest.MonkeyPatch) -> None:
    from unittest.mock import MagicMock

    from fastapi.testclient import TestClient

    from nomarr.helpers.request_throttle import FailureThrottle
    from nomarr.interfaces.api.api_app import api_app
    from nomarr.interfaces.api.auth import get_key_service
    from nomarr.interfaces.api.v1 import navidrome_v1_if

    keys = MagicMock()
    keys.enrol_navidrome_client.return_value = None
    monkeypatch.setattr(navidrome_v1_if, "_enrol_throttle", FailureThrottle(limit=5, window_s=60.0))
    api_app.dependency_overrides[get_key_service] = lambda: keys
    try:
        client = TestClient(api_app)
        statuses = [
            client.post("/api/v1/navidrome/enroll", json={"code": "wrongcode123"}).status_code for _ in range(6)
        ]
    finally:
        api_app.dependency_overrides.pop(get_key_service, None)

    assert statuses == [403] * 5 + [429]
    assert keys.enrol_navidrome_client.call_count == 5
