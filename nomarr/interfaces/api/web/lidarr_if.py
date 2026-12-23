"""Optional Lidarr connection endpoints: status, connection test, re-acquire and its outcomes."""

from __future__ import annotations

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from nomarr.facades.lidarr import LidarrFacade
from nomarr.helpers.constants.lidarr_limits import LIDARR_REACQUIRE_MAX_SONGS
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web.dependencies import get_lidarr_service

router = APIRouter(prefix="/lidarr", tags=["Lidarr"])


class LidarrStatusResponse(BaseModel):
    enabled: bool
    configured: bool
    queued_folders: int
    last_error: str | None


class LidarrTestResponse(BaseModel):
    ok: bool
    message: str
    version: str | None
    root_folders: list[str]


class LidarrReacquireRequest(BaseModel):
    song_ids: list[str] = Field(max_length=LIDARR_REACQUIRE_MAX_SONGS)  # nom1 SongLocator tokens
    force: bool = False  # send again even when the album was already grabbed


class LidarrReacquireResponse(BaseModel):
    accepted: int


class LidarrRequestResponse(BaseModel):
    song_id: str
    outcome: str  # searching, grabbed, queued, no_lossless, not_in_lidarr, failed
    detail: str | None
    requested_at: int


class LidarrRequestsResponse(BaseModel):
    requests: list[LidarrRequestResponse]


class LidarrFlushResponse(BaseModel):
    reported: int


@router.get("/status", dependencies=[Depends(verify_session)], response_model=LidarrStatusResponse)
async def get_status(service: Annotated[LidarrFacade, Depends(get_lidarr_service)]) -> LidarrStatusResponse:
    """Whether the Lidarr connection is on and complete (the UI shows nothing about Lidarr while it is off)."""
    status = await asyncio.to_thread(service.status)
    return LidarrStatusResponse(
        enabled=status.enabled,
        configured=status.configured,
        queued_folders=status.queued_folders,
        last_error=status.last_error,
    )


@router.post("/test", dependencies=[Depends(verify_session)], response_model=LidarrTestResponse)
async def test_connection(service: Annotated[LidarrFacade, Depends(get_lidarr_service)]) -> LidarrTestResponse:
    """Ask Lidarr who it is with the saved address and key."""
    result = await asyncio.to_thread(service.test)
    return LidarrTestResponse(
        ok=result.ok, message=result.message, version=result.version, root_folders=list(result.root_folders)
    )


@router.post(
    "/reacquire", dependencies=[Depends(verify_session)], response_model=LidarrReacquireResponse, status_code=202
)
async def reacquire(
    body: LidarrReacquireRequest, service: Annotated[LidarrFacade, Depends(get_lidarr_service)]
) -> LidarrReacquireResponse:
    """Send songs from the re-acquire list to Lidarr; each song's album is searched and a lossless release grabbed."""
    try:
        accepted = await asyncio.to_thread(service.reacquire, body.song_ids, force=body.force)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    return LidarrReacquireResponse(accepted=accepted)


@router.get("/requests", dependencies=[Depends(verify_session)], response_model=LidarrRequestsResponse)
async def list_requests(service: Annotated[LidarrFacade, Depends(get_lidarr_service)]) -> LidarrRequestsResponse:
    """What became of each song sent to Lidarr and still on the re-acquire list."""
    rows = await asyncio.to_thread(service.requests)
    return LidarrRequestsResponse(
        requests=[
            LidarrRequestResponse(song_id=token, outcome=r.outcome, detail=r.detail, requested_at=r.requested_at)
            for token, r in rows
        ]
    )


@router.post("/flush", dependencies=[Depends(verify_session)], response_model=LidarrFlushResponse)
async def flush(service: Annotated[LidarrFacade, Depends(get_lidarr_service)]) -> LidarrFlushResponse:
    """Report the queued folders to Lidarr now instead of at the next pass."""
    try:
        reported = await asyncio.to_thread(service.flush)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    return LidarrFlushResponse(reported=reported)
