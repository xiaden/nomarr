"""Response models of the training export."""

from __future__ import annotations

import base64
from typing import Literal

from pydantic import BaseModel

from nomarr.helpers.constants.training_export import TRAINING_EXPORT_BACKBONES
from nomarr.helpers.dto.training_export_dto import ExportPage, ExportSong
from nomarr.helpers.song_locator_codec import encode_song_locator


class ExportSongResponse(BaseModel):
    """One analysed song."""

    id: str  # Opaque SongLocator token
    artist: str | None
    title: str | None
    album: str | None
    year: int | None
    genres: list[str]
    moods: dict[str, list[str]]  # Nomarr's own mood words, by tier: strict, regular, loose
    vectors: dict[str, str]  # backbone: base64 of little-endian numbers of the reply's vector_dtype

    @classmethod
    def from_dto(cls, song: ExportSong) -> ExportSongResponse:
        return cls(
            id=encode_song_locator(song.song),
            artist=song.artist,
            title=song.title,
            album=song.album,
            year=song.year,
            genres=list(song.genres),
            moods={tier: list(words) for tier, words in song.moods.items()},
            vectors={name: base64.b64encode(data).decode("ascii") for name, data in song.vectors.items()},
        )


class ExportSongsResponse(BaseModel):
    """A page of the training export."""

    # version and the two counts are on the first page only (no cursor); null on the others.
    version: str | None  # changes when anything the export holds changes
    vector_dtype: Literal["float16"] = "float16"  # the stored type; bytes are little-endian
    backbones: dict[str, int]  # backbone: numbers per vector
    songs_total: int | None
    songs_left_out: int | None  # songs without one of the vectors
    songs: list[ExportSongResponse]
    next_cursor: str | None  # pass as ``cursor`` for the next page; null on the last

    @classmethod
    def from_dto(cls, page: ExportPage) -> ExportSongsResponse:
        return cls(
            version=None if page.state is None else page.state.version,
            backbones=dict(TRAINING_EXPORT_BACKBONES),
            songs_total=None if page.state is None else page.state.songs,
            songs_left_out=None if page.state is None else page.state.songs_left_out,
            songs=[ExportSongResponse.from_dto(song) for song in page.songs],
            next_cursor=None if page.next_after is None else encode_song_locator(page.next_after),
        )
