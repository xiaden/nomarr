"""Seasonal songs API models (Curate > Seasonal)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from nomarr.helpers.constants.seasons import SEASONAL_BULK_MAX

Season = Literal["christmas", "halloween"]
Source = Literal["user", "tag", "text", "sound"]


class SeasonInfoResponse(BaseModel):
    season: str
    label: str
    start: str
    end: str
    in_season: bool
    days_until_start: int
    songs: int


class SourceCountResponse(BaseModel):
    source: str
    songs: int


class SeasonOverviewResponse(BaseModel):
    season: str
    label: str
    confirmed: list[SourceCountResponse]
    suggested: list[SourceCountResponse]
    rejected: int


class SeasonalOverviewResponse(BaseModel):
    """Every season with its dates and what is marked for it."""

    seasons: list[SeasonInfoResponse]
    marks: list[SeasonOverviewResponse]


class SeasonalSongResponse(BaseModel):
    file_id: str
    season: str
    status: str
    source: str
    reason: str
    score: float | None
    title: str
    artist: str
    album: str
    path: str


class SeasonalPageResponse(BaseModel):
    total: int
    songs: list[SeasonalSongResponse]


class SeasonalScanResponse(BaseModel):
    songs_read: int
    suggested: list[SeasonOverviewResponse]
    sound_note: str


class DecideRequest(BaseModel):
    """A decision about songs: mark for a season, accept, reject, put back to review, or forget."""

    song_ids: list[str] = Field(min_length=1, max_length=SEASONAL_BULK_MAX)
    decision: Literal["mark", "confirm", "reject", "suggest", "clear"]
    season: Season | None = None


class DecisionResponse(BaseModel):
    changed_songs: int
    unchanged_songs: int


class ConfirmAllRequest(BaseModel):
    season: Season
    source: Source | None = None


class ConfirmAllResponse(BaseModel):
    changed_songs: int
