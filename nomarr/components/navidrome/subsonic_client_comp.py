"""Synchronous Subsonic API client for Navidrome communication."""

import logging
from typing import Any

import requests

from nomarr.helpers.exceptions import SubsonicApiError

logger = logging.getLogger(__name__)

_API_VERSION = "1.16.1"
_CLIENT_NAME = "nomarr"
_SALT_LENGTH = 12


class SubsonicClient:
    """Synchronous HTTP client for the Subsonic API of Navidrome, signed in with an API key.

    API keys need Navidrome 0.65.0 or newer. The older Subsonic sign-in, an MD5 of the password, is
    not supported.
    """

    def __init__(self, base_url: str, api_key: str) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._http = requests.Session()
        self._timeout = 60.0

    def close(self) -> None:
        """Close the underlying HTTP client to release resources."""
        self._http.close()

    def _request(
        self,
        endpoint: str,
        params: dict[str, str] | None = None,
        raw_params: list[tuple[str, str]] | None = None,
    ) -> dict[str, Any]:
        """Send a request and return the parsed Subsonic response body.

        A POST with form fields, which Navidrome reads like the query of a GET: an address ends up
        in proxy logs and in the text of every connection error, and the key must not.

        Raises:
            SubsonicApiError: If the Subsonic response status is not ``ok``.
            requests.HTTPError: If the HTTP status code indicates failure.

        """
        url = f"{self._base_url}/rest/{endpoint}"
        fields: list[tuple[str, str | int | float | bool | None]] = [
            ("apiKey", self._api_key),
            ("v", _API_VERSION),
            ("c", _CLIENT_NAME),
            ("f", "json"),
        ]
        if params:
            fields.extend((str(k), str(v)) for k, v in params.items())
        if raw_params:
            fields.extend(raw_params)

        response = self._http.post(url, data=fields, timeout=self._timeout, allow_redirects=False)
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

    def check_admin(self) -> None:
        """Ask for something only an admin gets, the user list, and drop the answer.

        Navidrome puts the same condition on ``startScan``, so this proves a rescan would be allowed
        without starting one.

        Raises:
            SubsonicApiError: The key is refused, or (code ``SUBSONIC_NOT_AUTHORIZED``) its account is no admin.
            requests.RequestException: Navidrome did not answer.

        """
        self._request("getUsers.view")

    def start_scan(self, full_scan: bool = False) -> dict[str, Any]:
        """Trigger a Navidrome library scan.

        The ``fullScan`` parameter is a Navidrome extension to the Subsonic API.
        """
        params: dict[str, str] = {}
        if full_scan:
            params["fullScan"] = "true"
        return self._request("startScan.view", params=params)
