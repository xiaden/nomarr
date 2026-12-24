"""Adding an artist Lidarr lacks, for a song whose folder names exactly one artist.

Lidarr only searches for artists it has. The artist is taken from the song's top folder under
Lidarr's root folder, because Lidarr keeps one folder per artist and has to find the file there
again. Only an exact name with a single match is added; anything else is left to the person.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Any

from nomarr.helpers.constants.lidarr_limits import LIDARR_SHARED_FOLDERS

#: Characters file names carry in place of ones a folder cannot hold, or that are typed in two ways.
_LOOKALIKES = str.maketrans({"\u2044": "/", "\u2019": "'", "\u2018": "'", "\u2010": "-", "\u2011": "-", "\u2013": "-"})


@dataclass(frozen=True)
class ArtistFolder:
    """The artist folder a file sits in, as Lidarr sees it."""

    name: str
    path: str
    root: dict[str, Any]  # Lidarr's root folder, with its default profiles


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def _name_key(name: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", name).translate(_LOOKALIKES).casefold().split())


def artist_folder(lidarr_path: str, root_folders: list[dict[str, Any]]) -> ArtistFolder | None:
    """The artist folder of the file at *lidarr_path*.

    ``None`` when the file is under no root folder, directly in one, or in a folder many artists share.
    """
    for root in sorted(root_folders, key=lambda r: -len(str(r["path"]))):
        base = str(root["path"]).rstrip("/")
        if not lidarr_path.startswith(base + "/"):
            continue
        name, inside, _ = lidarr_path[len(base) + 1 :].partition("/")
        if not inside or not name or _name_key(name) in LIDARR_SHARED_FOLDERS:
            return None
        return ArtistFolder(name=name, path=f"{base}/{name}", root=root)
    return None


def exact_matches(results: list[dict[str, Any]], name: str) -> list[dict[str, Any]]:
    """The artists among Lidarr's lookup *results* called *name*, one per MusicBrainz id."""
    wanted = _name_key(name)
    found = {
        str(r["foreignArtistId"]): r
        for r in results
        if r.get("foreignArtistId") and _name_key(str(r.get("artistName", ""))) == wanted
    }
    return list(found.values())


def new_artist(match: dict[str, Any], folder: ArtistFolder) -> dict[str, Any]:
    """What to send Lidarr to add *match* at *folder*: its root folder's default profiles, nothing monitored."""
    return {
        "foreignArtistId": match["foreignArtistId"],
        "artistName": match["artistName"],
        "path": folder.path,
        "qualityProfileId": folder.root["defaultQualityProfileId"],
        "metadataProfileId": folder.root["defaultMetadataProfileId"],
        "tags": list(folder.root.get("defaultTags") or []),
        "monitored": False,
        "monitorNewItems": "none",
        "addOptions": {"monitor": "none", "searchForMissingAlbums": False},
    }


def scan_pending(commands: list[dict[str, Any]], artist_path: str) -> bool:
    """Whether Lidarr has yet to read a newly added artist's folder.

    It first loads the artist's albums (a refresh of a new artist), then queues a scan of the folder.
    """
    wanted = _nfc(artist_path.rstrip("/"))
    for command in commands:
        if command.get("status") not in ("queued", "started"):
            continue
        body = command.get("body") or {}
        name = str(command.get("name", ""))
        if name in ("RefreshArtist", "BulkRefreshArtist") and (body.get("isNewArtist") or body.get("areNewArtists")):
            return True
        if name == "RescanFolders" and wanted in {_nfc(str(f).rstrip("/")) for f in body.get("folders") or []}:
            return True
    return False
