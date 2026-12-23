"""Seasonal songs endpoints (Curate > Seasonal): mark songs for a season, review suggestions, read season dates.

Auth: session token (verify_session).
"""

from __future__ import annotations

import asyncio
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from nomarr.facades.seasonal import SeasonalFacade, SeasonalScanRunningError
from nomarr.helpers.constants.seasons import SEASONAL_BULK_MAX, SEASONAL_PAGE_SIZE
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web.dependencies import get_seasonal_service

router = APIRouter(prefix="/seasonal", tags=["Seasonal"])

Service = Annotated[SeasonalFacade, Depends(get_seasonal_service)]
Season = Literal["christmas", "halloween"]
Status = Literal["confirmed", "suggested", "rejected"]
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


@router.get("", dependencies=[Depends(verify_session)])
async def seasonal_overview(service: Service) -> SeasonalOverviewResponse:
    """The seasons, their dates and how many songs are confirmed, suggested and rejected for each."""
    seasons, marks = await asyncio.gather(asyncio.to_thread(service.seasons), asyncio.to_thread(service.overview))
    return SeasonalOverviewResponse(
        seasons=[SeasonInfoResponse(**s) for s in seasons],
        marks=[SeasonOverviewResponse.model_validate(m) for m in marks],
    )


@router.get("/songs", dependencies=[Depends(verify_session)])
async def seasonal_songs(
    service: Service,
    status: Annotated[Status, Query()] = "suggested",
    season: Annotated[Season | None, Query()] = None,
    source: Annotated[Source | None, Query()] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = SEASONAL_PAGE_SIZE,
) -> SeasonalPageResponse:
    """One page of songs with a status, strongest evidence first."""
    page = await asyncio.to_thread(
        service.list_songs, status=status, season=season, source=source, limit=limit, offset=offset
    )
    return SeasonalPageResponse(total=page["total"], songs=[SeasonalSongResponse(**s) for s in page["songs"]])


@router.post("/scan", dependencies=[Depends(verify_session)])
async def seasonal_scan(service: Service) -> SeasonalScanResponse:
    """Look for evidence in the library's tags and sound; the result replaces the earlier suggestions."""
    try:
        result = await asyncio.to_thread(service.scan)
    except SeasonalScanRunningError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    return SeasonalScanResponse(
        songs_read=result["songs_read"],
        suggested=[SeasonOverviewResponse.model_validate(m) for m in result["suggested"]],
        sound_note=result["sound_note"],
    )


@router.post("/decide", dependencies=[Depends(verify_session)])
async def seasonal_decide(body: DecideRequest, service: Service) -> DecisionResponse:
    """Apply a decision to songs; every decision can be undone by its opposite."""
    try:
        counts = await asyncio.to_thread(service.decide, body.song_ids, body.decision, body.season)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    return DecisionResponse(**counts)


@router.post("/confirm-all", dependencies=[Depends(verify_session)])
async def seasonal_confirm_all(body: ConfirmAllRequest, service: Service) -> ConfirmAllResponse:
    """Accept every suggestion for a season (from one source when given)."""
    return ConfirmAllResponse(changed_songs=await asyncio.to_thread(service.confirm_all, body.season, body.source))
