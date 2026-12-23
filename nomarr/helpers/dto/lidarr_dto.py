"""Values of the optional Lidarr connection, shared by its components, service and facade."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LidarrRequestRecord:
    """What became of sending one song's album to Lidarr."""

    library_uuid: str
    normalized_path: str
    album_id: int | None
    outcome: str  # searching, grabbed, queued, no_lossless, not_in_lidarr, failed
    detail: str | None  # the release grabbed, or why it did not work
    requested_at: int = 0


@dataclass(frozen=True)
class LidarrSettings:
    """The connection as set in Settings (the key is the plaintext one, held only in memory)."""

    enabled: bool
    url: str
    api_key: str
    path_map: tuple[tuple[str, str], ...]  # (Lidarr prefix, Nomarr prefix)

    @property
    def usable(self) -> bool:
        return self.enabled and bool(self.url) and bool(self.api_key)


@dataclass(frozen=True)
class LidarrStatus:
    """What Settings and Curate show about the connection."""

    enabled: bool
    configured: bool
    queued_folders: int
    last_error: str | None


@dataclass(frozen=True)
class LidarrTestResult:
    """Outcome of Settings' Test connection."""

    ok: bool
    message: str
    version: str | None = None
    root_folders: tuple[str, ...] = ()


@dataclass(frozen=True)
class LidarrSong:
    """A song to find in Lidarr: where Nomarr has it."""

    library_uuid: str
    normalized_path: str
    path: str  # absolute, as Nomarr stores it
