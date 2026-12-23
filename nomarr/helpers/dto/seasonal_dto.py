"""Seasonal marks as the web UI and the Navidrome plugin API see them."""

from __future__ import annotations

from typing import TypedDict


class SeasonInfo(TypedDict):
    """One season: its dates, whether it is in season today, and how many songs are confirmed for it."""

    season: str
    label: str
    start: str  # MM-DD
    end: str  # MM-DD, may fall in the next year
    in_season: bool
    days_until_start: int  # 0 while in season
    songs: int


class SourceCount(TypedDict):
    """Songs from one source of evidence."""

    source: str
    songs: int


class SeasonOverview(TypedDict):
    """What is marked for one season, by status and source."""

    season: str
    label: str
    confirmed: list[SourceCount]
    suggested: list[SourceCount]
    rejected: int


class SeasonalSong(TypedDict):
    """A marked song as a review list shows it."""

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


class SeasonalPage(TypedDict):
    """One page of marked songs and how many there are in all."""

    total: int
    songs: list[SeasonalSong]


class SeasonalScanResult(TypedDict):
    """What a scan for evidence suggested."""

    songs_read: int
    suggested: list[SeasonOverview]
    sound_note: str  # why sound similarity made no suggestions, or ""


class DecisionCounts(TypedDict):
    """How many songs a decision changed."""

    changed_songs: int
    unchanged_songs: int
