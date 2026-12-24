"""Choosing which release to grab when Lidarr is asked for a better copy of an album.

An album often exists in several editions, and Lidarr refuses a download with fewer tracks than
the files it would replace. So the release has to be the edition that is there. Titles don't
settle that ("Album (2015)" can be either), but playing time does: an indexer that also lists the
release as constant-bitrate MP3 gives its length away by the size of that MP3.
"""

from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from nomarr.helpers.constants.lidarr_limits import (
    LIDARR_LENGTH_TOLERANCE_S,
    LIDARR_LOSSLESS_QUALITIES,
    LIDARR_MP3_BITRATES,
    LIDARR_OTHER_ALBUM_REJECTIONS,
    LIDARR_OVERRIDABLE_REJECTIONS,
)


@dataclass(frozen=True)
class Edition:
    """The edition of an album Lidarr has the files of."""

    album: str  # the album's own title, without the edition
    name: str  # the edition's title and what tells it from others, e.g. "Infest limited edition"
    seconds: float | None  # its playing time, when Lidarr knows it


def owned_edition(album: dict[str, Any]) -> Edition:
    """The edition Lidarr has selected for *album* (an ``/album/{id}`` answer)."""
    title = str(album.get("title") or "")
    editions = [r for r in album.get("releases") or [] if isinstance(r, dict)]
    owned = next((r for r in editions if r.get("monitored")), None)
    if owned is None:
        return Edition(title, title, None)
    # MusicBrainz lacks some lengths; another edition with as many tracks nearly always runs as long.
    same_tracks = [owned, *(r for r in editions if r.get("trackCount") == owned.get("trackCount"))]
    length = next((float(r["duration"]) / 1000 for r in same_tracks if r.get("duration")), None)
    return Edition(title, f"{owned.get('title') or title} {owned.get('disambiguation') or ''}".strip(), length)


def _quality(release: dict[str, Any]) -> str | None:
    return ((release.get("quality") or {}).get("quality") or {}).get("name")


def _blocking(release: dict[str, Any]) -> list[str]:
    reasons = [str(r) for r in release.get("rejections", [])]
    return [r for r in reasons if not r.startswith(LIDARR_OVERRIDABLE_REJECTIONS)]


def nothing_lossless_reason(releases: list[dict[str, Any]]) -> str:
    """Why a search left no lossless release to download, given what it returned."""
    if not releases:
        return "Lidarr's search found nothing"
    refused = [reason for r in releases if _quality(r) in LIDARR_LOSSLESS_QUALITIES for reason in _blocking(r)]
    if not refused:
        return f"{len(releases)} releases found, none lossless"
    if any(reason.startswith(LIDARR_OTHER_ALBUM_REJECTIONS) for reason in refused):
        return "Lidarr's search found only other albums"
    return f"Lidarr ruled out the lossless release: {refused[0]}"


def lossless_releases(releases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Lossless, not a discography, downloadable, and rejected for nothing a deliberate grab does not override."""

    def usable(release: dict[str, Any]) -> bool:
        return (
            _quality(release) in LIDARR_LOSSLESS_QUALITIES
            and not _blocking(release)
            and bool(release.get("downloadAllowed", False))
            and not release.get("discography")
        )

    return [r for r in releases if usable(r)]


def release_lengths(releases: list[dict[str, Any]]) -> dict[str, float]:
    """Playing time in seconds by release page, for the releases also listed as constant-bitrate MP3."""
    lengths: dict[str, float] = {}
    for quality, bitrate in LIDARR_MP3_BITRATES:  # the best one last, so that it wins
        for release in releases:
            if _quality(release) == quality and release.get("infoUrl") and release.get("size"):
                lengths[str(release["infoUrl"])] = float(release["size"]) * 8 / bitrate
    return lengths


def _letters(text: str) -> str:
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text).casefold())


def _is_album(release: dict[str, Any], album: str) -> bool:
    """Whether *release* is the album by name: a search for a self-titled album returns the artist's others too."""
    found, wanted = _letters(str(release.get("albumTitle") or "")), _letters(album)
    return not found or not wanted or found in wanted or wanted in found


def pick_release(releases: list[dict[str, Any]], artist: str, edition: Edition) -> dict[str, Any] | None:
    """The lossless release that is *edition*; ``None`` when there is none.

    A release whose playing time is known must run as long as the edition. One whose time is not
    known is taken on its title alone, and only when no release of the right length is there. Among
    several the title closest to "artist - edition" wins, then the smaller one.
    """
    lengths = release_lengths(releases)
    right_length, unknown_length = [], []
    for release in lossless_releases(releases):
        if not _is_album(release, edition.album):
            continue
        length = lengths.get(str(release.get("infoUrl")))
        if length is None or edition.seconds is None:
            unknown_length.append(release)
        elif abs(length - edition.seconds) <= LIDARR_LENGTH_TOLERANCE_S:
            right_length.append(release)
    want = f"{artist} - {edition.name}".lower()
    return max(
        right_length or unknown_length,
        key=lambda r: (difflib.SequenceMatcher(None, want, str(r.get("title", "")).lower()).ratio(), -r.get("size", 0)),
        default=None,
    )
