"""Deezer playlist fetcher using public API.

No authentication required. Fetches playlist tracks via:
GET https://api.deezer.com/playlist/{id}

The Deezer API returns track data including ISRC codes when available.
"""

import logging
from typing import Any
from urllib.parse import urljoin, urlsplit

import requests

from nomarr.helpers.checked_redirect_helper import is_https_on_hosts
from nomarr.helpers.constants import DEEZER_HOST, DEEZER_MAX_REDIRECTS, PLAYLIST_FETCH_TIMEOUT_S
from nomarr.helpers.dto.playlist_import_dto import PlaylistMetadata, PlaylistTrackInput

logger = logging.getLogger(__name__)

_DEEZER_API_BASE = "https://api.deezer.com"
_REQUEST_TIMEOUT = PLAYLIST_FETCH_TIMEOUT_S


class DeezerFetchError(Exception):
    """Raised when Deezer API request fails."""


def resolve_short_link(short_url: str) -> str:
    """Resolve a Deezer short link to get the actual playlist ID.

    Short links like https://link.deezer.com/s/xxx redirect to full URLs.

    Args:
        short_url: A link.deezer.com short URL

    Returns:
        The playlist ID extracted from the redirect target

    Raises:
        DeezerFetchError: If the short link cannot be resolved

    """
    url = f"https://{short_url.split('://', 1)[-1]}"  # short links are always fetched over HTTPS
    try:
        for _ in range(DEEZER_MAX_REDIRECTS + 1):
            if not _is_deezer_https(url):
                raise DeezerFetchError("Short link redirected outside Deezer")
            response = requests.head(url, allow_redirects=False, timeout=_REQUEST_TIMEOUT)
            if not response.is_redirect:
                return _playlist_id_from(url)
            url = urljoin(url, response.headers["location"])
    except requests.RequestException as e:
        raise DeezerFetchError(f"the short link could not be opened ({type(e).__name__})") from e
    raise DeezerFetchError("Short link redirected too many times")


def _is_deezer_https(url: str) -> bool:
    """Whether *url* is HTTPS on deezer.com or one of its subdomains, with no credentials or port."""
    return is_https_on_hosts(url, (DEEZER_HOST,), subdomains=True)


def _playlist_id_from(url: str) -> str:
    """The numeric playlist id in a deezer.com playlist URL (e.g. /us/playlist/12345)."""
    segments = urlsplit(url).path.split("/")
    if "playlist" in segments:
        index = segments.index("playlist") + 1
        if index < len(segments) and segments[index].isascii() and segments[index].isdigit():
            return segments[index]
    raise DeezerFetchError(f"Short link did not resolve to a playlist URL: {url}")


def fetch_deezer_playlist(
    playlist_id: str,
) -> tuple[PlaylistMetadata, list[PlaylistTrackInput]]:
    """Fetch a Deezer playlist by ID.

    Uses the public Deezer API (no authentication required).

    Args:
        playlist_id: The Deezer playlist ID (numeric string)

    Returns:
        Tuple of (playlist metadata, list of tracks)

    Raises:
        DeezerFetchError: If the API request fails or playlist not found

    """
    if not (playlist_id.isascii() and playlist_id.isdigit()):
        raise DeezerFetchError(f"Deezer playlist id is not numeric: {playlist_id!r}")
    url = f"{_DEEZER_API_BASE}/playlist/{playlist_id}"

    try:
        response = requests.get(url, allow_redirects=False, timeout=_REQUEST_TIMEOUT)
        response.raise_for_status()
        if response.is_redirect:
            raise DeezerFetchError("Deezer API redirected; not followed")
        data = response.json()

    except requests.RequestException as e:
        raise DeezerFetchError(f"Deezer did not answer as expected ({type(e).__name__})") from e

    # Check for API error response
    if "error" in data:
        error_message = data["error"].get("message", "Unknown error")
        raise DeezerFetchError(f"Deezer API error: {error_message}")

    # Extract metadata
    metadata = PlaylistMetadata(
        name=data.get("title", "Unknown Playlist"),
        description=data.get("description"),
        track_count=data.get("nb_tracks", 0),
        source_platform="deezer",
        source_url=data.get("link", f"https://www.deezer.com/playlist/{playlist_id}"),
    )

    # Extract tracks
    tracks = _extract_tracks(data.get("tracks", {}).get("data", []))

    # Handle pagination if there are more tracks
    tracks_data = data.get("tracks", {})
    next_url = tracks_data.get("next")

    while next_url:
        if not str(next_url).startswith(f"{_DEEZER_API_BASE}/"):
            logger.warning("[deezer] Next-page link points outside the Deezer API")
            raise DeezerFetchError("Deezer returned a next-page link outside its API; the playlist is incomplete")
        try:
            response = requests.get(next_url, allow_redirects=False, timeout=_REQUEST_TIMEOUT)
            response.raise_for_status()
            if response.is_redirect:
                logger.warning("[deezer] Next page redirected; not followed")
                raise DeezerFetchError("Deezer redirected a later page; the playlist is incomplete")
            page_data = response.json()
            if "error" in page_data or not isinstance(page_data.get("data"), list):
                # Deezer answers quota errors with HTTP 200 and an error body
                raise DeezerFetchError("Deezer returned an error on a later page; the playlist is incomplete")
            tracks.extend(_extract_tracks(page_data["data"], start=len(tracks)))
            next_url = page_data.get("next")
        except requests.RequestException as e:
            raise DeezerFetchError(f"Deezer stopped answering partway through the playlist ({type(e).__name__})") from e

    return metadata, tracks


def _extract_tracks(track_data: list[dict[str, Any]], start: int = 0) -> list[PlaylistTrackInput]:
    """Extract PlaylistTrackInput objects from Deezer track data.

    Args:
        track_data: List of track dicts from Deezer API
        start: Position in the playlist of the first track in *track_data*

    Returns:
        List of PlaylistTrackInput objects

    """
    tracks = []

    for i, track in enumerate(track_data, start):
        # Note: We include tracks even if readable=false because we only need
        # metadata for matching, not streaming. Geo-restricted tracks may still
        # exist in the user's local library.

        tracks.append(
            PlaylistTrackInput(
                title=track.get("title", ""),
                artist=track.get("artist", {}).get("name", ""),
                album=track.get("album", {}).get("title"),
                isrc=track.get("isrc"),
                duration_ms=track.get("duration", 0) * 1000,  # Deezer uses seconds
                position=i,
            )
        )

    return tracks
