"""Finding, in Lidarr, the artist and album a Nomarr file or folder belongs to.

Matching is by path: Lidarr's track files carry their absolute path, so a Nomarr song is
translated to the path Lidarr would hold it under (see ``lidarr_paths_comp``) and looked up
among its artist's track files.
"""

from __future__ import annotations

import unicodedata
from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from nomarr.components.lidarr.lidarr_artist_comp import ArtistFolder, artist_folder
from nomarr.components.lidarr.lidarr_paths_comp import lidarr_paths_for
from nomarr.helpers.constants.lidarr_limits import LIDARR_CONTROL_ARTISTS, LIDARR_SHARED_FOLDERS

if TYPE_CHECKING:
    from nomarr.components.lidarr.lidarr_client_comp import LidarrClient


@dataclass(frozen=True)
class FoundTrack:
    """The Lidarr side of a Nomarr song."""

    artist_id: int
    artist_name: str
    album_id: int


def _files_held(artist: dict[str, Any]) -> int:
    return int((artist.get("statistics") or {}).get("trackFileCount") or 0)


class LidarrCatalog:
    """Lidarr's artists, and per artist its track files, read once and kept for as long as the catalog is."""

    def __init__(self, client: LidarrClient, path_map: tuple[tuple[str, str], ...]) -> None:
        self._client = client
        self._path_map = path_map
        self.root_folders = client.root_folders()
        self._root_folders = [str(r["path"]) for r in self.root_folders]
        artists = client.artists()
        artists_proper = [a for a in artists if str(a.get("artistName", "")).casefold() not in LIDARR_SHARED_FOLDERS]
        by_size = sorted((a for a in artists_proper if _files_held(a)), key=_files_held, reverse=True)
        self._biggest = [int(a["id"]) for a in by_size[:LIDARR_CONTROL_ARTISTS]]
        self._artist_ids = {str(a["foreignArtistId"]) for a in artists if a.get("foreignArtistId")}
        found = [
            (unicodedata.normalize("NFC", str(a["path"]).rstrip("/")), int(a["id"]), str(a.get("artistName", "")))
            for a in artists
            if a.get("path")
        ]
        self._artists = sorted(found, key=lambda a: -len(a[0]))  # (NFC path, id, name), longest path first
        self._files: dict[int, dict[str, int]] = {}  # artist id -> {NFC track file path: album id}

    def _artist_for(self, lidarr_path: str) -> tuple[int, str] | None:
        for path, artist_id, name in self._artists:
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
            album_id = self._files_of(artist_id).get(candidate)
            if album_id is not None:
                return FoundTrack(artist_id=artist_id, artist_name=name, album_id=album_id)
        return None

    def _files_of(self, artist_id: int) -> dict[str, int]:
        if artist_id not in self._files:
            self._files[artist_id] = {
                unicodedata.normalize("NFC", str(f["path"])): int(f["albumId"])
                for f in self._client.track_files(artist_id)
                if f.get("path") and f.get("albumId") is not None
            }
        return self._files[artist_id]

    def control_albums(self) -> list[int]:
        """The biggest album of each artist with the most files: albums a working search should find."""
        albums = (Counter(self._files_of(artist_id).values()).most_common(1) for artist_id in self._biggest)
        return [top[0][0] for top in albums if top]

    def artist_file(self, nomarr_path: str, library_root: str) -> tuple[int, str] | None:
        """The Lidarr artist whose folder *nomarr_path* lies in, and its path there in the file's own spelling."""
        for candidate in lidarr_paths_for(nomarr_path, library_root, self._path_map, self._root_folders, nfc=False):
            artist = self._artist_for(unicodedata.normalize("NFC", candidate))
            if artist is not None:
                return artist[0], candidate
        return None

    def artist_path(self, nomarr_path: str, library_root: str) -> str | None:
        """The folder of the Lidarr artist *nomarr_path* lies in, ``None`` when Lidarr has no such artist."""
        for candidate in self.lidarr_paths(nomarr_path, library_root):
            for path, _, _ in self._artists:
                if candidate.startswith(path + "/"):
                    return path
        return None

    def holds_artists(self, lidarr_folder: str) -> bool:
        """Whether Lidarr keeps artists inside *lidarr_folder*, so the folder is a shelf and no artist itself."""
        prefix = unicodedata.normalize("NFC", lidarr_folder).rstrip("/") + "/"
        return any(path.startswith(prefix) for path, _, _ in self._artists)

    def has_artist_id(self, foreign_id: str) -> bool:
        """Whether Lidarr has the artist with this MusicBrainz id, in any folder."""
        return foreign_id in self._artist_ids

    def artist_folder(self, nomarr_path: str, library_root: str) -> ArtistFolder | None:
        """The artist folder of *nomarr_path* on Lidarr's side, in the folder's own spelling."""
        raw = lidarr_paths_for(nomarr_path, library_root, self._path_map, self._root_folders, nfc=False)
        return next((f for f in (artist_folder(p, self.root_folders) for p in raw) if f is not None), None)

    def managed_folders(self, nomarr_folder: str, library_root: str) -> list[str]:
        """Lidarr-side paths of a Nomarr folder that lie inside an artist Lidarr manages (what is worth a rescan).

        The paths keep the folder's own spelling; only the artist lookup compares NFC forms.
        """
        raw = lidarr_paths_for(nomarr_folder, library_root, self._path_map, self._root_folders, nfc=False)
        return [p for p in raw if self._artist_for(unicodedata.normalize("NFC", p)) is not None]
