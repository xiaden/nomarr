"""Finding, in Lidarr, the artist and album a Nomarr file or folder belongs to.

Matching is by path: Lidarr's track files carry their absolute path, so a Nomarr song is
translated to the path Lidarr would hold it under (see ``lidarr_paths_comp``) and looked up
among its artist's track files.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import TYPE_CHECKING

from nomarr.components.lidarr.lidarr_paths_comp import lidarr_paths_for

if TYPE_CHECKING:
    from nomarr.components.lidarr.lidarr_client_comp import LidarrClient


@dataclass(frozen=True)
class FoundTrack:
    """The Lidarr side of a Nomarr song."""

    artist_id: int
    artist_name: str
    album_id: int


class LidarrCatalog:
    """Lidarr's artists, and per artist its track files, read once and kept for one batch of lookups."""

    def __init__(self, client: LidarrClient, path_map: tuple[tuple[str, str], ...]) -> None:
        self._client = client
        self._path_map = path_map
        self._root_folders = [str(r["path"]) for r in client.root_folders()]
        self._artists: list[tuple[str, int, str]] | None = None  # (NFC path, id, name), longest path first
        self._files: dict[int, dict[str, int]] = {}  # artist id -> {NFC track file path: album id}

    def _artist_list(self) -> list[tuple[str, int, str]]:
        if self._artists is None:
            found = [
                (unicodedata.normalize("NFC", str(a["path"]).rstrip("/")), int(a["id"]), str(a.get("artistName", "")))
                for a in self._client.artists()
                if a.get("path")
            ]
            self._artists = sorted(found, key=lambda a: -len(a[0]))
        return self._artists

    def _artist_for(self, lidarr_path: str) -> tuple[int, str] | None:
        for path, artist_id, name in self._artist_list():
            if lidarr_path == path or lidarr_path.startswith(path + "/"):
                return artist_id, name
        return None

    def lidarr_paths(self, nomarr_path: str, library_root: str) -> list[str]:
        """Where Lidarr may hold *nomarr_path*."""
        return lidarr_paths_for(nomarr_path, library_root, self._path_map, self._root_folders)

    def find_track(self, nomarr_path: str, library_root: str) -> FoundTrack | None:
        """The Lidarr artist and album of the file at *nomarr_path*; ``None`` when Lidarr has no track file at it."""
        for candidate in self.lidarr_paths(nomarr_path, library_root):
            artist = self._artist_for(candidate)
            if artist is None:
                continue
            artist_id, name = artist
            if artist_id not in self._files:
                self._files[artist_id] = {
                    unicodedata.normalize("NFC", str(f["path"])): int(f["albumId"])
                    for f in self._client.track_files(artist_id)
                    if f.get("path") and f.get("albumId") is not None
                }
            album_id = self._files[artist_id].get(candidate)
            if album_id is not None:
                return FoundTrack(artist_id=artist_id, artist_name=name, album_id=album_id)
        return None

    def managed_folders(self, nomarr_folder: str, library_root: str) -> list[str]:
        """Lidarr-side paths of a Nomarr folder that lie inside an artist Lidarr manages (what is worth a rescan).

        The paths keep the folder's own spelling; only the artist lookup compares NFC forms.
        """
        raw = lidarr_paths_for(nomarr_folder, library_root, self._path_map, self._root_folders, nfc=False)
        return [p for p in raw if self._artist_for(unicodedata.normalize("NFC", p)) is not None]
