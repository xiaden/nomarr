"""What the training export reads: songs with their whole-song vectors."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity


@dataclass(frozen=True, slots=True)
class ExportVectors:
    """One song's stored vectors: per backbone, its little-endian float16 bytes."""

    song: SongIdentity
    vectors: Mapping[str, bytes]


@dataclass(frozen=True, slots=True)
class ExportVectorPage:
    """A page of songs in library UUID, path order; ``next_after`` is the song the next page starts after."""

    songs: tuple[ExportVectors, ...]
    next_after: SongIdentity | None


@dataclass(frozen=True, slots=True)
class ExportState:
    """The whole export now: its version, its songs, and the songs left out for lack of a vector."""

    version: str
    songs: int
    songs_left_out: int


@dataclass(frozen=True, slots=True)
class ExportSong:
    """One exported song: its identity, what its tags say and its vectors."""

    song: SongIdentity
    artist: str | None
    title: str | None
    album: str | None
    year: int | None
    genres: tuple[str, ...]
    moods: Mapping[str, tuple[str, ...]]
    vectors: Mapping[str, bytes]


@dataclass(frozen=True, slots=True)
class ExportPage:
    """A page of exported songs; the first page also carries the state of the whole export."""

    state: ExportState | None
    songs: tuple[ExportSong, ...]
    next_after: SongIdentity | None
