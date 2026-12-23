"""Song path and song alchemy API models (web UI)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from nomarr.helpers.constants.seasons import SEASONAL_SONGS_DESCRIPTION
from nomarr.helpers.constants.song_mix import (
    SONG_ALCHEMY_DEFAULT_COUNT,
    SONG_ALCHEMY_DEFAULT_WEIGHT,
    SONG_ALCHEMY_MAX_SEEDS,
    SONG_ALCHEMY_MAX_WEIGHT,
    SONG_ALCHEMY_MIN_WEIGHT,
    SONG_MIX_MAX_LENGTH,
    SONG_PATH_DEFAULT_LENGTH,
    SONG_PATH_MIN_LENGTH,
)


class SongPathRequest(BaseModel):
    """A start song, an end song, and how many songs the path has."""

    start_file_id: str = Field(..., description="Opaque SongLocator token of the first song")
    end_file_id: str = Field(..., description="Opaque SongLocator token of the last song")
    length: int = Field(SONG_PATH_DEFAULT_LENGTH, ge=SONG_PATH_MIN_LENGTH, le=SONG_MIX_MAX_LENGTH)
    backbone_id: str | None = Field(None, description="Backbone to walk through; the personal-mix backbone if empty")
    seasonal_songs: Literal["exclude", "include"] = Field(default="exclude", description=SEASONAL_SONGS_DESCRIPTION)


class WeightedSong(BaseModel):
    """A song to add to or subtract from an alchemy mix, with its weight."""

    file_id: str = Field(..., description="Opaque SongLocator token")
    weight: float = Field(SONG_ALCHEMY_DEFAULT_WEIGHT, ge=SONG_ALCHEMY_MIN_WEIGHT, le=SONG_ALCHEMY_MAX_WEIGHT)


class SongAlchemyRequest(BaseModel):
    """Songs to add ("more like these") and subtract ("less like this"), and how many songs to return."""

    add: list[WeightedSong] = Field(..., min_length=1, max_length=SONG_ALCHEMY_MAX_SEEDS)
    subtract: list[WeightedSong] = Field(default_factory=list, max_length=SONG_ALCHEMY_MAX_SEEDS)
    count: int = Field(SONG_ALCHEMY_DEFAULT_COUNT, ge=1, le=SONG_MIX_MAX_LENGTH)
    backbone_id: str | None = Field(None, description="Backbone to search; the personal-mix backbone if empty")
    seasonal_songs: Literal["exclude", "include"] = Field(default="exclude", description=SEASONAL_SONGS_DESCRIPTION)


class SongMixSong(BaseModel):
    """One song of a path or mix."""

    file_id: str | None = Field(None, description="Opaque SongLocator token (nomarr_file_key)")
    title: str
    artist: str
    album: str
    score: float = Field(
        ...,
        description="Path: cosine similarity to the previous song (1 for the first). Alchemy: similarity to the target.",
    )


class SongMixResponse(BaseModel):
    """The songs in order, and the backbone they were found with."""

    songs: list[SongMixSong]
    backbone_id: str


class SongMixBackbone(BaseModel):
    """A backbone a path or mix can be made with."""

    backbone_id: str
    songs: int


class SongMixBackbones(BaseModel):
    """The backbones with a searchable index, and the one used when a request names none."""

    backbones: list[SongMixBackbone]
    default: str
