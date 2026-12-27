"""Every API route requires authentication unless it is deliberately public."""

from __future__ import annotations

import pytest
from fastapi.routing import APIRoute

# Health checks, login, and the static UI shell are the only unauthenticated routes.
PUBLIC_ROUTES = {
    ("GET", "/info"),
    ("POST", "/api/web/authentication/login"),
    # Authorised by the current password, throttled like the login; the first sign-in has no session yet.
    ("POST", "/api/web/authentication/password"),
    # The API reference: the schema is in the public repository, and it holds no data.
    ("GET", "/docs"),
    # Authorised by its one-time enrolment code (KeyFacade.enrol_navidrome_client).
    ("POST", "/api/v1/navidrome/enroll"),
    ("GET", "/"),
    ("GET", "/{full_path:path}"),
}


def _api_routes(routes: list[object]) -> list[object]:
    """Every endpoint route, through included routers (FastAPI wraps them; ``app.routes`` alone misses them)."""
    found: list[object] = []
    for route in routes:
        if hasattr(route, "effective_route_contexts"):
            found += route.effective_route_contexts()
        elif isinstance(route, APIRoute) or hasattr(route, "dependant"):
            found.append(route)
    return found


def _dependency_names(dependant: object) -> set[str]:
    names: set[str] = set()
    for dep in getattr(dependant, "dependencies", []):
        names.add(getattr(dep.call, "__name__", ""))
        names |= _dependency_names(dep)
    return names


@pytest.mark.spec("20261221-073411-every-session-facing-web-route-rejects-unauthenticated-requests-with-401")
@pytest.mark.proves(
    "Only the health check, login, changing the password (which takes the current one), plugin enrolment, the page shell, the API reference page and signed play links work without any."
)
@pytest.mark.unit
def test_non_public_routes_require_authentication(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PG_DATABASE_URL", "postgresql+psycopg2://unused:unused@localhost:1/unused")
    from nomarr.interfaces.api.api_app import api_app

    routes = _api_routes(api_app.routes)
    # The tests below are listed from these routes: one the list misses would go unchecked without a word.
    listed = {(method, route.path_format) for route in routes for method in route.methods}
    documented = {(m.upper(), path) for path, item in api_app.openapi()["paths"].items() for m in item}
    assert documented <= listed, sorted(documented - listed)

    unauthenticated = {
        (method, route.path)
        for route in routes
        if not any(name.startswith("verify") for name in _dependency_names(route.dependant))
        for method in route.methods
    }

    assert unauthenticated <= PUBLIC_ROUTES, sorted(unauthenticated - PUBLIC_ROUTES)


@pytest.mark.spec("20261225-230618-a-request-refused-for-bad-input-changes-nothing")
@pytest.mark.proves("A request refused for bad input changes nothing.")
@pytest.mark.unit
@pytest.mark.parametrize("field", ["max_songs", "min_songs"])
def test_playlist_sizes_must_be_positive(field: str) -> None:
    from pydantic import ValidationError

    from nomarr.interfaces.api.v1.navidrome_v1_if import GeneratePlaylistsRequest

    with pytest.raises(ValidationError):
        GeneratePlaylistsRequest(user_id="u", playlist_type="familiar", plays=[], **{field: 0})


@pytest.mark.spec("20261221-073412-ui-openapi-json-is-the-committed-api-contract-and-matches-the-running-ap")
@pytest.mark.proves("the schema must build and include the events endpoint")
@pytest.mark.unit
def test_openapi_schema_builds(monkeypatch: pytest.MonkeyPatch) -> None:
    """ui/ generates its API types from this schema (ADR-006)."""
    monkeypatch.setenv("PG_DATABASE_URL", "postgresql+psycopg2://unused:unused@localhost:1/unused")
    from nomarr.interfaces.api.api_app import api_app

    api_app.openapi_schema = None
    assert "/api/web/events" in api_app.openapi()["paths"]


@pytest.mark.spec("20261221-073412-ui-openapi-json-is-the-committed-api-contract-and-matches-the-running-ap")
@pytest.mark.proves("must be a faithful dump of the FastAPI app's OpenAPI schema")
@pytest.mark.unit
@pytest.mark.checkout_only
def test_committed_openapi_matches_the_api(monkeypatch: pytest.MonkeyPatch) -> None:
    """The types in ui/ describe the real API. Regenerate with scripts/dump_openapi.py and `npm run
    api:types --prefix ui`.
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
@pytest.mark.spec("20261221-073411-every-session-facing-web-route-rejects-unauthenticated-requests-with-401")
@pytest.mark.proves("The integration endpoints for Navidrome need the API key or an enrolled plugin credential.")
@pytest.mark.unit
def test_v1_info_requires_the_api_key() -> None:
    from fastapi.testclient import TestClient

    from nomarr.interfaces.api.api_app import api_app

    assert TestClient(api_app).get("/api/v1/info").status_code == 401


# Spec: the sixth failed login within a minute gets 429 with Retry-After; a correct password still works before that.
@pytest.mark.spec("20261222-231257-unauthenticated-credential-endpoints-throttle-a-client-after-repeated-fa")
@pytest.mark.proves(
    "Every endpoint that accepts a credential without a session (the web login, changing the password and Navidrome plugin enrolment) refuses a client for a while after repeated failures, counting each client by its real address: forwarded addresses are believed only from proxies the admin configured, and the memory used for counting is bounded."
)
@pytest.mark.unit
@pytest.mark.parametrize("guesses", ["login", "password", "both"])
def test_login_is_throttled_after_five_failures(guesses: str, monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi.testclient import TestClient

    from nomarr.helpers.request_throttle import FailureThrottle
    from nomarr.interfaces.api.api_app import api_app
    from nomarr.interfaces.api.web import auth_if

    monkeypatch.setattr(auth_if, "_login_throttle", FailureThrottle(limit=5, window_s=60.0))
    monkeypatch.setattr(auth_if, "get_admin_password_hash", lambda: "hash")
    monkeypatch.setattr(auth_if, "verify_password", lambda password, _hash: password == "right")
    monkeypatch.setattr(auth_if, "create_session", lambda: "token")
    monkeypatch.setattr(auth_if, "must_choose_password", lambda: False)
    monkeypatch.setattr(auth_if, "change_admin_password", lambda _current, _new: None)
    client = TestClient(api_app)
    login = "/api/web/authentication/login"
    attempts = {
        "login": (login, {"password": "wrong"}),
        "password": ("/api/web/authentication/password", {"current_password": "wrong", "new_password": "n"}),
    }
    # Spec: guesses at either place count together, so there is no second set of five.
    order = [guesses] * 5 if guesses != "both" else ["login", "password", "login", "password", "login"]

    statuses = [client.post(attempts[kind][0], json=attempts[kind][1]).status_code for kind in order]
    blocked = client.post(login, json={"password": "right"})

    assert statuses == [403] * 5
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0


# Spec: wrong enrolment codes are throttled the same way (5 per minute per client).
@pytest.mark.spec("20261222-231257-unauthenticated-credential-endpoints-throttle-a-client-after-repeated-fa")
@pytest.mark.proves(
    "Every endpoint that accepts a credential without a session (the web login, changing the password and Navidrome plugin enrolment) refuses a client for a while after repeated failures, counting each client by its real address: forwarded addresses are believed only from proxies the admin configured, and the memory used for counting is bounded."
)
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


def _protected_requests() -> list[tuple[str, str]]:
    import os

    # Importing the app needs a database URL; set one only for the import, never for the rest of the run.
    had = "PG_DATABASE_URL" in os.environ
    os.environ.setdefault("PG_DATABASE_URL", "postgresql+psycopg2://unused:unused@localhost:1/unused")
    try:
        from nomarr.interfaces.api.api_app import api_app
    finally:
        if not had:
            del os.environ["PG_DATABASE_URL"]

    return sorted(
        (method, route.path)
        for route in _api_routes(api_app.routes)
        for method in route.methods
        if (method, route.path) not in PUBLIC_ROUTES and method != "HEAD"
    )


# Spec: every route outside the public list refuses a request with no credential, or a wrong one,
# with 401 before any service runs. Listed from the app's own routes, so a route added later is covered.
@pytest.mark.spec("20261221-073411-every-session-facing-web-route-rejects-unauthenticated-requests-with-401")
@pytest.mark.proves("answer 401 when no valid session credential is sent, before touching any service")
@pytest.mark.unit
@pytest.mark.parametrize(("method", "path"), _protected_requests())
@pytest.mark.parametrize("credential", ["none", "wrong"])
def test_every_protected_route_refuses_a_missing_or_wrong_credential(
    method: str, path: str, credential: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    import re
    from types import SimpleNamespace

    from fastapi.testclient import TestClient

    import nomarr.app
    from nomarr.interfaces.api.api_app import api_app

    # The real credential checks, against a key store that knows no key, client or session.
    keys = SimpleNamespace(
        verify_api_key=lambda _t: False, verify_navidrome_client=lambda _t: False, validate_session=lambda _t: False
    )
    monkeypatch.setattr(nomarr.app, "application", SimpleNamespace(services={"keys": keys}))

    url = re.sub(r"\{[^}]+\}", "x", path)
    headers = {} if credential == "none" else {"Authorization": "Bearer not-a-real-key"}
    response = TestClient(api_app, raise_server_exceptions=False).request(method, url, headers=headers)

    # A wrong API key is refused with 403 (authenticated as nobody); everything else with 401.
    assert response.status_code in ({401} if credential == "none" or "/api/web/" in path else {401, 403}), (
        method,
        path,
        response.status_code,
        response.text[:200],
    )


@pytest.mark.spec("20261225-230618-a-credential-opens-only-the-routes-it-is-meant-for")
@pytest.mark.proves(
    "Each credential opens only its own part: a web session the web UI routes, the API key all integration routes, and a plugin credential the Navidrome ones."
)
@pytest.mark.unit
@pytest.mark.parametrize(("method", "path"), _protected_requests())
def test_a_valid_credential_opens_only_its_own_routes(method: str, path: str, monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio
    from types import SimpleNamespace

    from fastapi import HTTPException
    from fastapi.security import HTTPAuthorizationCredentials

    import nomarr.app
    from nomarr.interfaces.api import auth
    from nomarr.interfaces.api.api_app import api_app

    keys = SimpleNamespace(
        verify_api_key=lambda t: t == "api-key",
        verify_navidrome_client=lambda t: t == "plugin",
        validate_session=lambda t: t == "session",
    )
    monkeypatch.setattr(nomarr.app, "application", SimpleNamespace(services={"keys": keys}))
    route = next(r for r in _api_routes(api_app.routes) if r.path == path and method in r.methods)
    checks = [
        getattr(auth, name)
        for name in _dependency_names(route.dependant)
        if name in {"verify_key", "verify_navidrome_access", "verify_session"}
    ]
    if not checks:
        assert "verify_play_link" in _dependency_names(route.dependant)
        return

    def opens(token: str) -> bool:
        try:
            for check in checks:
                asyncio.run(check(HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)))
        except HTTPException:
            return False
        return True

    if path.startswith("/api/web/"):
        expected = {"session"}
    elif path.startswith("/api/v1/navidrome/"):
        expected = {"api-key", "plugin"}
    else:
        expected = {"api-key"}
    assert {token for token in ("session", "api-key", "plugin") if opens(token)} == expected
