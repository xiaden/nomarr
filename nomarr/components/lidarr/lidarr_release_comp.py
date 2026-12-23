"""Choosing which release to grab when Lidarr is asked for a better copy of an album."""

from __future__ import annotations

import difflib
from typing import Any

from nomarr.helpers.constants.lidarr_limits import LIDARR_LOSSLESS_QUALITIES, LIDARR_OVERRIDABLE_REJECTIONS


def _usable(release: dict[str, Any]) -> bool:
    """Lossless, not a discography, downloadable, and rejected for nothing a deliberate grab does not override."""
    quality = ((release.get("quality") or {}).get("quality") or {}).get("name")
    blocking = [r for r in release.get("rejections", []) if not str(r).startswith(LIDARR_OVERRIDABLE_REJECTIONS)]
    return (
        quality in LIDARR_LOSSLESS_QUALITIES
        and not blocking
        and bool(release.get("downloadAllowed", False))
        and not release.get("discography")
    )


def pick_release(releases: list[dict[str, Any]], artist: str, album: str) -> dict[str, Any] | None:
    """The usable lossless release whose title is closest to "artist - album"; ties go to the smaller one.

    ``None`` when no release qualifies.
    """
    want = f"{artist} - {album}".lower()
    candidates = [r for r in releases if _usable(r)]
    if not candidates:
        return None
    return max(
        candidates,
        key=lambda r: (difflib.SequenceMatcher(None, want, str(r.get("title", "")).lower()).ratio(), -r.get("size", 0)),
    )
