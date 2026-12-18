"""Every API route requires authentication unless it is deliberately public."""

from __future__ import annotations

import pytest
from fastapi.routing import APIRoute

# Health checks, login, and the static UI shell are the only unauthenticated routes.
PUBLIC_ROUTES = {
    ("GET", "/info"),
    ("GET", "/api/v1/info"),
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
