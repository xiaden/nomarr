"""Season marks: which songs belong to a season, and on what evidence."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity


@dataclass(frozen=True, slots=True)
class SeasonSuggestion:
    """Evidence that *song* belongs to *season*: where it came from, why, and how strong when it is a score."""

    song: SongIdentity
    season: str
    source: str
    reason: str
    score: float | None = None


@dataclass(frozen=True, slots=True)
class SeasonMark:
    """A song's stored season mark with the tags a review list shows."""

    song: SongIdentity
    season: str
    status: str
    source: str
    reason: str
    score: float | None
    title: str
    artist: str
    album: str
    path: str


@dataclass(frozen=True, slots=True)
class SeasonCount:
    """How many songs hold *status* for *season* from *source*."""

    season: str
    status: str
    source: str
    songs: int


@dataclass(frozen=True, slots=True)
class SeasonalFilter:
    """Which songs a search may return by their season mark.

    ``exclude`` leaves out every song confirmed for one of *seasons* (everyday mixes); ``only`` keeps just the
    songs confirmed for them (a season's mix).
    """

    mode: Literal["exclude", "only"]
    seasons: tuple[str, ...]

    @classmethod
    def leaving_out(cls, seasons: tuple[str, ...]) -> SeasonalFilter | None:
        """The filter of an everyday mix: ``None`` (nothing to leave out) when no season is kept out."""
        return cls("exclude", seasons) if seasons else None
