"""Results of Curate's format conversion: the dry run, the job, and the re-acquire list."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity


@dataclass(frozen=True)
class PlanSourceGroup:
    """Songs of one source format that get the same action in the dry run."""

    source: str  # codec family, e.g. "flac", "mp3"
    lossless: bool
    action: str  # "convert" | "skip"
    reason: str
    songs: int
    bytes_now: int
    bytes_after: int
    reacquire: int  # predicted from file-size bitrates; the lowpass check runs only on conversion


@dataclass(frozen=True)
class PlanFile:
    """One file the job would convert."""

    path: str
    source: str
    estimated_kbps: int | None
    bytes_now: int
    bytes_after: int
    reacquire: str | None


@dataclass(frozen=True)
class FormatPlan:
    """Dry run: what converting a library (or one folder of it) would do, from database facts alone."""

    target: str
    songs: int
    convert: int
    skip: int
    bytes_now: int  # of the files that would be converted
    bytes_after: int
    reacquire: int
    groups: list[PlanSourceGroup]
    files: list[PlanFile]  # first files to convert, path order
    files_truncated: bool


@dataclass
class ConversionFailure:
    path: str
    reason: str


@dataclass
class ConversionResult:
    """Outcome of one conversion job."""

    songs: int = 0
    converted: int = 0
    skipped: int = 0
    failed: int = 0
    busy: int = 0  # claimed by another worker; picked up by the next run
    flagged: int = 0  # newly flagged for re-acquiring
    recorded: int = 0  # songs whose source was recorded for the first time
    bytes_before: int = 0  # of the converted files
    bytes_after: int = 0
    skip_reasons: dict[str, int] = field(default_factory=dict)
    failures: list[ConversionFailure] = field(default_factory=list)
    cancelled: bool = False


@dataclass
class TagCleanResult:
    """Outcome of one clean-format-tags job."""

    files: int = 0
    cleaned: int = 0  # files that had other containers' fields removed or tags renamed
    skipped: int = 0  # changed on disk since the last scan, or missing
    failed: int = 0
    busy: int = 0  # claimed by another worker; picked up by the next run
    removed: dict[str, int] = field(default_factory=dict)  # lower-cased tag name -> files it was removed from
    renamed: int = 0  # files whose MusicBrainz tags had another container's names
    failures: list[ConversionFailure] = field(default_factory=list)
    cancelled: bool = False


@dataclass(frozen=True)
class FlaggedSong:
    """A song flagged for re-acquiring, with what the re-acquire list shows of it and of its reason."""

    song: SongIdentity
    path: str
    reason: str
    source: str | None
    folder: str  # the album: the library-relative folder the file lies in
    title: str
    artist: str
    album: str
    total_albums: int  # albums with songs flagged for the same reason (and matching the same search)
    total_songs: int  # the songs flagged for that reason in those albums
    sendable_albums: int  # albums of them that can be sent to Lidarr: none under way, and not already downloading
    sendable_songs: int  # songs those albums would put in line
    outcome: str | None  # what became of sending it to Lidarr; None when never sent
    detail: str | None


@dataclass(frozen=True)
class ReacquireSong:
    file_id: str  # nom1 SongLocator token
    title: str
    artist: str
    album: str
    path: str
    source: str | None
    outcome: str | None  # what became of sending it to Lidarr; None when never sent
    detail: str | None


@dataclass(frozen=True)
class ReacquireAlbum:
    album_id: str  # nom1 SongLocator token of the album's first song; names the album when sending or dismissing it
    folder_key: str  # library and folder the album was grouped by; stays when its first song is dismissed
    name: str  # from the songs' album tags, else the folder's name
    artist: str  # from the songs' artist tags, else empty
    songs: list[ReacquireSong]  # the album's songs flagged for the group's reason, by path


@dataclass(frozen=True)
class ReacquireGroup:
    reason: str
    albums: list[ReacquireAlbum]
    total_albums: int
    total_songs: int
    sendable_albums: int  # albums of this group that can be sent to Lidarr
    sendable_songs: int
