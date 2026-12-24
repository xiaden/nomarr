"""Seasonal songs endpoints (Curate > Seasonal): mark songs for a season, review suggestions, read season dates.

Auth: session token (verify_session).
"""

from __future__ import annotations

import asyncio
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from nomarr.facades.seasonal import SeasonalFacade, SeasonalScanRunningError
from nomarr.helpers.constants.seasons import SEASONAL_PAGE_SIZE, EvidenceSource, SeasonName
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.types.seasonal_types import (
    ConfirmAllRequest,
    ConfirmAllResponse,
    DecideRequest,
    DecisionResponse,
    KeepOutRequest,
    SeasonalOverviewResponse,
    SeasonalPageResponse,
    SeasonalScanResponse,
    SeasonalSongResponse,
    SeasonInfoResponse,
    SeasonOverviewResponse,
)
from nomarr.interfaces.api.web.dependencies import get_seasonal_service

router = APIRouter(prefix="/seasonal", tags=["Seasonal"])

Service = Annotated[SeasonalFacade, Depends(get_seasonal_service)]
Status = Literal["confirmed", "suggested", "rejected"]


@router.get("", dependencies=[Depends(verify_session)])
async def seasonal_overview(service: Service) -> SeasonalOverviewResponse:
    """The seasons, their dates and how many songs are confirmed, suggested and rejected for each."""
    seasons, marks = await asyncio.gather(asyncio.to_thread(service.seasons), asyncio.to_thread(service.overview))
    return SeasonalOverviewResponse(
        seasons=[SeasonInfoResponse(**s) for s in seasons],
        marks=[SeasonOverviewResponse.model_validate(m) for m in marks],
    )


@router.put("/seasons/{season}", dependencies=[Depends(verify_session)])
async def seasonal_keep_out(season: SeasonName, body: KeepOutRequest, service: Service) -> SeasonInfoResponse:
    """Say whether a season's confirmed songs stay out of everyday mixes, or play all year."""
    await asyncio.to_thread(service.keep_out, season, body.kept_out)
    seasons = await asyncio.to_thread(service.seasons)
    return SeasonInfoResponse(**next(s for s in seasons if s["season"] == season))


@router.get("/songs", dependencies=[Depends(verify_session)])
async def seasonal_songs(
    service: Service,
    status: Annotated[Status, Query()] = "suggested",
    season: Annotated[SeasonName | None, Query()] = None,
    source: Annotated[EvidenceSource | None, Query()] = None,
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
    """Look for evidence in the library's tags; the result replaces the earlier suggestions."""
    try:
        result = await asyncio.to_thread(service.scan)
    except SeasonalScanRunningError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    return SeasonalScanResponse(
        songs_read=result["songs_read"],
        suggested=[SeasonOverviewResponse.model_validate(m) for m in result["suggested"]],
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
