"""Synchronous Subsonic API client for Navidrome communication."""

import hashlib
import logging
import secrets
from typing import Any

import requests

from nomarr.helpers.exceptions import SubsonicApiError

logger = logging.getLogger(__name__)

_API_VERSION = "1.16.1"
_CLIENT_NAME = "nomarr"
_SALT_LENGTH = 12


class SubsonicClient:
    """Synchronous HTTP client for the Subsonic/Navidrome API using token-based auth."""

    def __init__(self, base_url: str, user: str, password: str) -> None:
        self._base_url = base_url.rstrip("/")
        self._user = user
        self._password = password
        self._http = requests.Session()
        self._timeout = 60.0

    def close(self) -> None:
        """Close the underlying HTTP client to release resources."""
        self._http.close()

    def _make_auth_params(self) -> dict[str, str]:
        """Generate per-request auth parameters using the Subsonic token scheme."""
        salt = secrets.token_hex(_SALT_LENGTH // 2)  # 12 hex chars
        token = hashlib.md5((self._password + salt).encode()).hexdigest()  # nosec B324: Subsonic token auth is md5(password + salt) by protocol
        return {
            "u": self._user,
            "t": token,
            "s": salt,
            "v": _API_VERSION,
            "c": _CLIENT_NAME,
            "f": "json",
        }

    def _request(
        self,
        endpoint: str,
        params: dict[str, str] | None = None,
        raw_params: list[tuple[str, str]] | None = None,
    ) -> dict[str, Any]:
        """Send a GET request and return the parsed Subsonic response body.

        Raises:
            SubsonicApiError: If the Subsonic response status is not ``ok``.
            requests.HTTPError: If the HTTP status code indicates failure.

        """
        url = f"{self._base_url}/rest/{endpoint}"
        query_params: list[tuple[str, str | int | float | bool | None]] = list(self._make_auth_params().items())
        if params:
            query_params.extend((str(k), str(v)) for k, v in params.items())
        if raw_params:
            query_params.extend(raw_params)

        response = self._http.get(url, params=query_params, timeout=self._timeout, allow_redirects=False)
        if response.is_redirect:
            raise requests.HTTPError("Navidrome answered with a redirect; not followed", response=response)
        response.raise_for_status()

        data: dict[str, Any] = response.json()
        subsonic_response: dict[str, Any] = data.get("subsonic-response", {})

        status = subsonic_response.get("status", "")
        if status != "ok":
            error = subsonic_response.get("error", {})
            raise SubsonicApiError(
                code=error.get("code", -1),
                message=error.get("message", f"Unknown Subsonic error (status={status})"),
            )

        return subsonic_response

    def ping(self) -> bool:
        """Test the connection to the Subsonic server."""
        try:
            self._request("ping.view")
        except SubsonicApiError, requests.RequestException:
            return False
        return True

    def start_scan(self, full_scan: bool = False) -> dict[str, Any]:
        """Trigger a Navidrome library scan.

        The ``fullScan`` parameter is a Navidrome extension to the Subsonic API.
        """
        params: dict[str, str] = {}
        if full_scan:
            params["fullScan"] = "true"
        return self._request("startScan.view", params=params)
