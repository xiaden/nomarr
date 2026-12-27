"""A small client for Lidarr's v1 HTTP API: only the calls Nomarr's connection makes.

Every call sends the API key in the ``X-Api-Key`` header; it is never put in a URL, a log
line or an error message. Redirects are not followed, so the key only ever goes to the
configured address. Failures raise :class:`LidarrError` with a message safe to show.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

import requests

from nomarr.helpers.constants.lidarr_limits import (
    LIDARR_CALL_TIMEOUT_S,
    LIDARR_EVENT_FILE_IMPORTED,
    LIDARR_QUEUE_PAGE,
    LIDARR_SEARCH_TIMEOUT_S,
)

logger = logging.getLogger(__name__)


class LidarrError(Exception):
    """Lidarr could not be reached, refused the key, or answered with an error."""


def normalize_url(url: str) -> str:
    """Lidarr's base address without a trailing slash.

    Raises:
        LidarrError: The address is empty or not an http(s) URL.

    """
    text = (url or "").strip().rstrip("/")
    parts = urlsplit(text)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        msg = "The Lidarr URL must start with http:// or https://"
        raise LidarrError(msg)
    if parts.username or parts.password:
        msg = "Put only the address in the Lidarr URL; the API key has its own field"
        raise LidarrError(msg)
    return text


class LidarrClient:
    """Calls to one Lidarr instance."""

    def __init__(self, url: str, api_key: str) -> None:
        self._base = f"{normalize_url(url)}/api/v1"
        if not api_key:
            msg = "No Lidarr API key is set"
            raise LidarrError(msg)
        self._http = requests.Session()
        self._http.headers["X-Api-Key"] = api_key

    def close(self) -> None:
        self._http.close()

    def _call(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        body: object | None = None,
        timeout: float = LIDARR_CALL_TIMEOUT_S,
    ) -> Any:
        try:
            response = self._http.request(
                method, f"{self._base}{path}", params=params, json=body, timeout=timeout, allow_redirects=False
            )
        except requests.Timeout:
            msg = f"Lidarr did not answer within {int(timeout)} s"
            raise LidarrError(msg) from None
        except requests.RequestException as exc:
            # The exception text can carry the URL; the key is only ever in a header, so this is safe to show.
            msg = f"Lidarr could not be reached: {type(exc).__name__}"
            raise LidarrError(msg) from None
        if response.is_redirect:
            msg = (
                f"Lidarr answered {response.status_code} (a redirect) to {method} {path}; set the URL Lidarr answers on"
            )
            raise LidarrError(msg)
        if response.status_code in (401, 403):
            msg = "Lidarr refused the API key"
            raise LidarrError(msg)
        if response.status_code >= 400:
            msg = f"Lidarr answered {response.status_code} to {method} {path}"
            raise LidarrError(msg)
        if not response.content:
            return None
        try:
            return response.json()
        except ValueError:
            msg = f"Lidarr's answer to {method} {path} was not JSON (is the URL Lidarr's?)"
            raise LidarrError(msg) from None

    def system_status(self) -> dict[str, Any]:
        return dict(self._call("GET", "/system/status"))

    def root_folders(self) -> list[dict[str, Any]]:
        return list(self._call("GET", "/rootfolder"))

    def artists(self) -> list[dict[str, Any]]:
        return list(self._call("GET", "/artist", timeout=LIDARR_SEARCH_TIMEOUT_S))

    def find_artists(self, name: str) -> list[dict[str, Any]]:
        """Artists Lidarr's metadata server knows by *name*, whether or not Lidarr has them."""
        return list(self._call("GET", "/artist/lookup", params={"term": name}, timeout=LIDARR_SEARCH_TIMEOUT_S))

    def add_artist(self, artist: dict[str, Any]) -> None:
        """Add an artist; Lidarr then loads its albums and scans its folder in its own time."""
        self._call("POST", "/artist", body=artist, timeout=LIDARR_SEARCH_TIMEOUT_S)

    def commands(self) -> list[dict[str, Any]]:
        """What Lidarr is doing and has queued to do."""
        return list(self._call("GET", "/command"))

    def track_files(self, artist_id: int) -> list[dict[str, Any]]:
        return list(self._call("GET", "/trackfile", params={"artistId": artist_id}))

    def album(self, album_id: int) -> dict[str, Any]:
        return dict(self._call("GET", f"/album/{album_id}"))

    def queued_album_ids(self) -> set[int]:
        """Albums Lidarr is downloading now."""
        page = self._call("GET", "/queue", params={"pageSize": LIDARR_QUEUE_PAGE})
        records = page.get("records", []) if isinstance(page, dict) else []
        try:
            return {int(r["albumId"]) for r in records if isinstance(r, dict) and r.get("albumId") is not None}
        except TypeError, ValueError:
            msg = "Lidarr's download queue could not be read"
            raise LidarrError(msg) from None

    def imported_files(self, album_id: int, since_ms: int) -> list[str]:
        """Paths, as Lidarr sees them, of the album's files it has put in place since *since_ms*.

        From Lidarr's history, which keeps every import with its date, also after a restart.
        """
        params = {"albumId": album_id, "eventType": LIDARR_EVENT_FILE_IMPORTED, "pageSize": LIDARR_QUEUE_PAGE}
        page = self._call("GET", "/history", params=params)
        records = page.get("records", []) if isinstance(page, dict) else []
        try:
            return [
                str(r["data"]["importedPath"])
                for r in records
                if datetime.fromisoformat(r["date"]).timestamp() * 1000 >= since_ms
                and (r.get("data") or {}).get("importedPath")
            ]
        except AttributeError, KeyError, TypeError, ValueError:
            msg = "Lidarr's history could not be read"
            raise LidarrError(msg) from None

    def releases(self, album_id: int) -> list[dict[str, Any]]:
        """The album's interactive search: every release the indexers offer (slow)."""
        return list(self._call("GET", "/release", params={"albumId": album_id}, timeout=LIDARR_SEARCH_TIMEOUT_S))

    def indexers_paused(self) -> bool:
        """Whether Lidarr has paused every indexer after errors, so that its searches find nothing."""
        return any(
            h.get("source") == "IndexerStatusCheck" and h.get("type") == "error" for h in self._call("GET", "/health")
        )

    def grab(self, guid: str, indexer_id: int) -> None:
        """Download one release from an interactive search, as the web UI's "download anyway" does."""
        self._call("POST", "/release", body={"guid": guid, "indexerId": indexer_id})

    def guesses(self, folder: str, artist_id: int) -> list[dict[str, Any]]:
        """What Lidarr takes the unmatched files in *folder* for (its manual import; slow, changes nothing)."""
        params = {
            "folder": folder,
            "artistId": artist_id,
            "filterExistingFiles": "true",
            "replaceExistingFiles": "false",
        }
        return list(self._call("GET", "/manualimport", params=params, timeout=LIDARR_SEARCH_TIMEOUT_S))

    def confirm_guesses(self, files: list[dict[str, Any]]) -> None:
        """Tell Lidarr which songs these files are; it takes that in when its other work allows."""
        body = {"name": "ManualImport", "files": files, "importMode": "auto", "replaceExistingFiles": False}
        self._call("POST", "/command", body=body)

    def rescan_folders(self, folders: list[str]) -> None:
        """Ask Lidarr to rescan folders: files gone are dropped, new files imported, nothing new added."""
        self._call(
            "POST",
            "/command",
            body={"name": "RescanFolders", "folders": folders, "filter": "known", "addNewArtists": False},
        )
