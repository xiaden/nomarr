"""What every request and response passes: a size limit, security headers, and the API reference page.

The page's policy allows its own files only, so a script that slipped into a tag or a genre text
would not run and could not read the session token. An API answer opened as a page may do nothing.
HSTS is not sent from here: Nomarr itself speaks plain HTTP, so that belongs to the proxy that holds
the certificate (docs/user/deployment.md).
"""

from __future__ import annotations

import base64
import hashlib
from typing import TYPE_CHECKING

from fastapi import HTTPException
from fastapi.responses import HTMLResponse
from starlette.datastructures import MutableHeaders

from nomarr.helpers.constants.request_limits import MAX_REQUEST_BYTES

if TYPE_CHECKING:
    from starlette.types import ASGIApp, Message, Receive, Scope, Send

# Styles set on elements by the UI libraries (menus, charts) need 'unsafe-inline'; scripts never do.
PAGE_POLICY = (
    "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
    "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'self'"
)
API_POLICY = "default-src 'none'; frame-ancestors 'none'; sandbox"

_SWAGGER = "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.36.0"
_SWAGGER_JS_SHA384 = "fUpRgC19yPykTqzdrUbdAg8NTiu16NEKf9U12J+IJWCg8/1mEI8f2+PEIz60Wyd+"
_SWAGGER_CSS_SHA384 = "z/AtSaOHGn5MJ5auAHXUypohywlIWLBZo1jeGmhdpVIbCnFhxAH92cwdV41oyINc"
_START_REFERENCE = "SwaggerUIBundle({url: '/openapi.json', dom_id: '#reference', deepLinking: true});"
_START_HASH = base64.b64encode(hashlib.sha256(_START_REFERENCE.encode()).digest()).decode()
REFERENCE_POLICY = (
    f"default-src 'none'; script-src 'sha256-{_START_HASH}' {_SWAGGER}/swagger-ui-bundle.js; "
    f"style-src 'unsafe-inline' {_SWAGGER}/swagger-ui.css; img-src 'self' data:; connect-src 'self'; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)
_REFERENCE_PAGE = f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>Nomarr API</title>
    <link rel="stylesheet" href="{_SWAGGER}/swagger-ui.css" integrity="sha384-{_SWAGGER_CSS_SHA384}" crossorigin="anonymous" />
  </head>
  <body>
    <div id="reference"></div>
    <script src="{_SWAGGER}/swagger-ui-bundle.js" integrity="sha384-{_SWAGGER_JS_SHA384}" crossorigin="anonymous"></script>
    <script>{_START_REFERENCE}</script>
  </body>
</html>
"""


def api_reference() -> HTMLResponse:
    """The interactive API reference. Its script comes from a CDN and runs next to the session token,
    so its exact version and content are fixed: the browser refuses any other file.
    """
    return HTMLResponse(_REFERENCE_PAGE, headers={"Content-Security-Policy": REFERENCE_POLICY})


class RequestGuard:
    """ASGI middleware: refuses an oversized body (413) and adds the browser headers to every response."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        policy = API_POLICY if scope["path"].startswith("/api/") else PAGE_POLICY

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.setdefault("Content-Security-Policy", policy)
                headers.setdefault("X-Content-Type-Options", "nosniff")
                headers.setdefault("Referrer-Policy", "same-origin")
            await send(message)

        received = 0

        async def receive_limited() -> Message:
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > MAX_REQUEST_BYTES:
                raise HTTPException(status_code=413, detail="Request is too large")
            return message

        await self._app(scope, receive_limited, send_with_headers)
