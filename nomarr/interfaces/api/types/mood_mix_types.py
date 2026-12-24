"""Mood mix API models (web UI)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from nomarr.helpers.constants.seasons import SEASONAL_SONGS_DESCRIPTION

MoodName = Literal["happy", "sad", "aggressive", "relaxed", "party", "danceable"]


class MoodMixRequest(BaseModel):
    """A mood, a seed song or none, and how many songs to return."""

    file_id: str | None = Field(
        None, description="Opaque SongLocator token of the seed song; without one, songs with the most of the mood"
    )
    mood: MoodName
    count: int = Field(50, ge=1, le=100)
    seasonal_songs: Literal["exclude", "include"] = Field(default="exclude", description=SEASONAL_SONGS_DESCRIPTION)


class MoodMixSong(BaseModel):
    """One song of the mix."""

    file_id: str | None = Field(None, description="Opaque SongLocator token (nomarr_file_key)")
    title: str
    artist: str
    album: str
    score: float | None = Field(
        None, description="Cosine similarity of the song's kind of the mood to the seed's; none without a seed"
    )


class MoodMixResponse(BaseModel):
    """The mix: best first with a seed, the strongest tier first without one."""

    songs: list[MoodMixSong]


class MoodMixStatus(BaseModel):
    """Whether mood mixes can be made yet, and the state of the index behind them."""

    ready: bool
    moods: list[MoodName]
    stale: bool = Field(False, description="Songs were analysed or re-analysed since the index was built")
    building: bool = False
    done: int = 0
    total: int = 0
    songs: int | None = None
    built_at_ms: int | None = None
    error: str | None = Field(None, description="Why the last build failed")
    gave_up: bool = Field(
        False, description="Automatic builds stopped after repeated failures; Build starts them again"
    )


class MoodMixRebuildStarted(BaseModel):
    """Whether a build started (false: one is already running)."""

    started: bool
