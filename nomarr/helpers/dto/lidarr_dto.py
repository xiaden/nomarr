"""Values of the optional Lidarr connection, shared by its components, service and facade."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LidarrRequestRecord:
    """What became of sending one song's album to Lidarr."""

    library_uuid: str
    normalized_path: str
    album_id: int | None
    outcome: str  # one of the REQUEST_ constants in lidarr_limits
    detail: str | None  # the release grabbed, or why it did not work
    requested_at: int = 0


@dataclass(frozen=True)
class LidarrAccepted:
    """What putting flagged songs in line took: the songs, and the albums (folders) they lie in."""

    albums: int
    songs: int


@dataclass(frozen=True)
class LidarrSettings:
    """The connection as set in Settings (the key is the plaintext one, held only in memory)."""

    enabled: bool
    url: str
    api_key: str
    path_map: tuple[tuple[str, str], ...]  # (Lidarr prefix, Nomarr prefix)
    add_artists: bool = False  # add an artist Lidarr lacks when a song is sent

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
class LidarrTurn:
    """The album folder next in line, and how its first song got there (one of ``REQUESTS_WAITING``)."""

    library_uuid: str
    folder: str
    outcome: str


@dataclass(frozen=True)
class LidarrLine:
    """The songs sent to Lidarr: how many wait, what is being worked on, and what became of the rest."""

    waiting_songs: int
    waiting_albums: int
    current: str | None  # the album folder being worked on, library-relative
    held: str | None  # why the line is not moving
    counts: dict[str, int]  # outcome -> albums
    recent: list[tuple[str, LidarrRequestRecord]]  # (song token, record), latest first, without songs in line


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
