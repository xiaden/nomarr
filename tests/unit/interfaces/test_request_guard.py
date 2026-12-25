"""Every request is limited in size, and every response tells the browser what it may do."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import re
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from fastapi.testclient import TestClient

from nomarr.helpers.constants.request_limits import MAX_REQUEST_BYTES

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("PG_DATABASE_URL", "postgresql+psycopg2://unused:unused@localhost:1/unused")
    from nomarr.interfaces.api.api_app import api_app

    return TestClient(api_app, raise_server_exceptions=False)


def _policy(response) -> dict[str, list[str]]:
    parts = response.headers["content-security-policy"].split(";")
    return {name: values for name, *values in (part.split() for part in parts)}


@pytest.mark.spec("20261225-080749-a-browser-runs-only-nomarr-s-own-scripts-on-nomarr-s-pages")
@pytest.mark.proves(
    "The web interface may load and run only files Nomarr itself serves, an API answer opened as a page may do nothing, and content is never read as another type than the one declared."
)
@pytest.mark.unit
def test_the_page_runs_only_its_own_files_and_an_api_answer_runs_nothing(client: TestClient) -> None:
    page, answer = client.get("/explore"), client.get("/api/web/info")

    assert _policy(page)["default-src"] == ["'self'"]
    assert "script-src" not in _policy(page)  # so default-src decides, without 'unsafe-inline'
    assert _policy(page)["object-src"] == ["'none'"]
    assert _policy(answer) == {"default-src": ["'none'"], "frame-ancestors": ["'none'"], "sandbox": []}
    assert page.headers["x-content-type-options"] == answer.headers["x-content-type-options"] == "nosniff"


@pytest.mark.spec("20261225-080749-a-browser-runs-only-nomarr-s-own-scripts-on-nomarr-s-pages")
@pytest.mark.proves("its script comes from outside, in one fixed version whose content the browser checks")
@pytest.mark.unit
def test_the_api_reference_runs_one_checked_script_from_outside(client: TestClient) -> None:
    page = client.get("/docs")

    scripts = re.findall(r"<script([^>]*)>(.*?)</script>", page.text, re.DOTALL)
    outside = [attrs for attrs, _body in scripts if "src=" in attrs]
    inline = [body for attrs, body in scripts if "src=" not in attrs]
    assert len(outside) == 1 and re.search(r"@\d+\.\d+\.\d+/", outside[0]) and 'integrity="sha384-' in outside[0]
    own = {f"'sha256-{base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()}'" for body in inline}
    address = re.search(r'src="([^"]+)"', outside[0])
    assert address is not None
    assert set(_policy(page)["script-src"]) == own | {address[1]}


@pytest.mark.spec("20261225-080632-a-request-may-be-only-so-large-whoever-sends-it")
@pytest.mark.proves("A request body over a fixed size, far above the largest real one, is refused as it arrives.")
@pytest.mark.unit
@pytest.mark.parametrize("path", ["/api/web/authentication/login", "/api/web/library", "/api/v1/navidrome/enroll"])
def test_an_oversized_body_is_refused_without_reading_the_rest(client: TestClient, path: str) -> None:
    chunk = b"a" * (1024 * 1024)
    taken = 0

    async def receive() -> dict[str, object]:
        nonlocal taken
        taken += len(chunk)
        return {"type": "http.request", "body": chunk, "more_body": True}  # never ends

    sent: list[dict[str, object]] = []

    async def send(message: dict[str, object]) -> None:
        sent.append(message)

    scope = {
        "type": "http", "method": "POST", "path": path, "raw_path": path.encode(), "query_string": b"",
        "headers": [(b"content-type", b"application/json")], "http_version": "1.1", "scheme": "http",
        "client": ("192.0.2.1", 1), "server": ("nomarr", 80), "root_path": "",
    }  # fmt: skip
    asyncio.run(client.app(scope, receive, send))

    assert sent[0]["status"] == 413
    assert taken <= MAX_REQUEST_BYTES + len(chunk)


@pytest.mark.spec("20261221-061019-web-ui-sessions-are-persisted-with-an-expiry-and-revoked-by-logout-or-pa")
@pytest.mark.proves("A response that stays open, such as the live status, ends within seconds of its session.")
@pytest.mark.unit
def test_the_live_status_ends_when_its_session_does(monkeypatch: pytest.MonkeyPatch) -> None:
    from nomarr.interfaces.api.web import events_if

    monkeypatch.setattr(events_if, "_TICK_SECONDS", 0)
    snapshots: Iterator[int] = iter(range(1000))
    valid = [True]

    async def connected() -> bool:
        return False

    async def read() -> int:
        response = await events_if.status_events(
            SimpleNamespace(is_disconnected=connected),  # type: ignore[arg-type]
            SimpleNamespace(snapshot=lambda: next(snapshots)),  # type: ignore[arg-type]
            lambda: valid[0],
        )
        seen = 0
        async for _event in response.body_iterator:
            seen += 1
            if seen == 12:
                valid[0] = False  # signed out in another tab
        return seen

    # Spec: it was still answering well after the first checks, and stopped at the next one.
    assert 12 <= asyncio.run(read()) < 12 + events_if._SESSION_CHECK_TICKS + 1


def _own_error(_key: str, _value: object) -> None:
    from nomarr.components.conversion.format_policy_comp import parse_reacquire_kbps

    parse_reacquire_kbps("mp3")


def _library_error(_key: str, _value: object) -> None:
    import json

    json.loads("{secret")  # a ValueError too, raised inside the standard library


@pytest.mark.spec("20261221-073411-errors-shown-to-users-or-clients-are-replaced-by-a-generic-message-and-t")
@pytest.mark.proves(
    "Where an exception is shown to a user or API client its text is replaced by a fixed generic message and the full exception is logged"
)
@pytest.mark.unit
@pytest.mark.parametrize(
    ("fails", "shown"), [(_own_error, "is not codec:kbps"), (_library_error, "Something unexpected")]
)
def test_an_unforeseen_error_is_logged_and_not_shown(
    client: TestClient, caplog: pytest.LogCaptureFixture, fails, shown: str
) -> None:
    """Spec: only a sentence Nomarr wrote for the user is shown, though both errors have the same type."""
    from nomarr.interfaces.api.api_app import api_app
    from nomarr.interfaces.api.auth import verify_session
    from nomarr.interfaces.api.web.dependencies import get_config_service

    overrides = {verify_session: lambda: None, get_config_service: lambda: SimpleNamespace(set=fails)}
    api_app.dependency_overrides.update(overrides)
    try:
        answer = client.post("/api/web/config", json={"key": "lidarr_url", "value": "x"})
    finally:
        for dependency in overrides:
            del api_app.dependency_overrides[dependency]

    assert answer.status_code == 400
    assert shown in answer.json()["detail"]
    if fails is _library_error:
        assert "line 1 column" not in answer.text
        assert "JSONDecodeError" in caplog.text
