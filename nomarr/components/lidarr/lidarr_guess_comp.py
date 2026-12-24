"""Confirming Lidarr's own guess for a file it has not matched to an album.

Lidarr leaves a file unmatched when its tags differ too much from the album's in MusicBrainz, for
example when only the guest artist is named. Its guess is often right all the same, and it offers
it in its manual import. A guess is confirmed when the song's title and length agree with it. The
album may differ: a wrong album costs an extra download, but a wrong song would replace the file
with something else.

Confirming a file that already lies in the artist's folder changes Lidarr's record only: the file
is not moved, and Lidarr writes tags to it only if it is set to do so for all files.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from nomarr.helpers.constants.lidarr_limits import LIDARR_SONG_LENGTH_TOLERANCE_S


@dataclass(frozen=True)
class Guess:
    """What Lidarr takes one file for."""

    path: str  # NFC
    album_id: int
    release_id: int
    track_id: int
    file: dict[str, Any]  # what to send to confirm it


_BRACKETS = re.compile(r"[(\[{][^)\]}]*[)\]}]")
_GUEST_OR_VERSION = re.compile(r"\s(?:feat|ft|featuring)\b.*|\s[-\u2013\u2014]\s.*", re.IGNORECASE)


def _letters(text: str) -> str:
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text).casefold())


def _song(title: str) -> str:
    """The title without guests, versions and other additions; the whole title when nothing else is left."""
    return _letters(_GUEST_OR_VERSION.sub("", _BRACKETS.sub(" ", title))) or _letters(title)


def _seconds(duration: object) -> float | None:
    """The length in Lidarr's reading of a file ("00:03:00.0047500")."""
    try:
        hours, minutes, seconds = str(duration).split(":")
        return int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    except ValueError:
        return None


def same_song(tags: dict[str, Any], track: dict[str, Any]) -> bool:
    """Whether a file with *tags* is Lidarr's *track*, by title and length.

    Guests and versions in a title are written in many ways, so they don't count; the length tells
    a live version or a remix apart. Without both lengths the whole title has to agree.
    """
    ours, theirs = str(tags.get("title") or ""), str(track.get("title") or "")
    length, wanted = _seconds(tags.get("duration")), float(track.get("duration") or 0) / 1000
    if not length or not wanted:
        return bool(_letters(ours)) and _letters(ours) == _letters(theirs)
    return bool(_song(ours)) and _song(ours) == _song(theirs) and abs(length - wanted) <= LIDARR_SONG_LENGTH_TOLERANCE_S


def read_guess(item: dict[str, Any], artist_id: int) -> Guess | str:
    """The guess in one manual-import *item*, or why it cannot be confirmed."""
    album = item.get("album") or {}
    tracks = item.get("tracks") or []
    if not album.get("id") or not item.get("albumReleaseId"):
        return "it has the artist, but found no album this file could be from"
    if not tracks:
        return f"it has no free place for this file on {album.get('title')}; it may be a second copy"
    label = f"{tracks[0].get('title')} on {album.get('title')}"
    if int((item.get("artist") or {}).get("id") or 0) != artist_id or len(tracks) != 1:
        return f"it takes this file for {label}, so nothing was sent"
    if not same_song(item.get("audioTags") or {}, tracks[0]):
        return f"it takes this file for {label}, so nothing was sent"
    if tracks[0].get("hasFile"):
        return f"it already has another file for {label}"
    path = str(item["path"])
    return Guess(
        path=unicodedata.normalize("NFC", path),
        album_id=int(album["id"]),
        release_id=int(item["albumReleaseId"]),
        track_id=int(tracks[0]["id"]),
        file={
            "path": path,
            "artistId": artist_id,
            "albumId": int(album["id"]),
            "albumReleaseId": int(item["albumReleaseId"]),
            "trackIds": [int(tracks[0]["id"])],
            "quality": item.get("quality"),
            "indexerFlags": int(item.get("indexerFlags") or 0),
            "disableReleaseSwitching": False,
        },
    )


def keeps_edition(album: dict[str, Any], release_id: int) -> bool:
    """Whether confirming a file as *release_id* leaves the files Lidarr has of *album* where they are.

    Lidarr holds one edition of an album, and a confirmed file selects its own.
    """
    if not (album.get("statistics") or {}).get("trackFileCount"):
        return True
    return any(r.get("monitored") and r.get("id") == release_id for r in album.get("releases") or [])


def confirm_pending(commands: list[dict[str, Any]]) -> bool:
    """Whether Lidarr has yet to take in confirmed files."""
    return any(c.get("name") == "ManualImport" and c.get("status") in ("queued", "started") for c in commands)
