"""Optional Lidarr connection endpoints: status, connection test, re-acquire and its outcomes."""

from __future__ import annotations

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from nomarr.facades.lidarr import LidarrFacade
from nomarr.helpers.constants.lidarr_limits import LIDARR_REACQUIRE_MAX_ALBUMS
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
    #: A nom1 SongLocator token per album, as listed.
    album_ids: list[str] = Field(max_length=LIDARR_REACQUIRE_MAX_ALBUMS)


class LidarrReacquireAllRequest(BaseModel):
    reason: str = Field(max_length=255)  # the re-acquire group
    search: str = Field(default="", max_length=200)  # only the group's songs matching this, as in the list


class LidarrReacquireResponse(BaseModel):
    albums: int  # albums put in line
    songs: int  # their flagged songs put in line; one already sent with success is not counted


class LidarrRequestResponse(BaseModel):
    song_id: str
    outcome: str  # searching, grabbed, queued, arrived, dropped, no_lossless, other_edition, not_in_lidarr, artist_added, matched, changed, failed
    detail: str | None
    requested_at: int


class LidarrLineResponse(BaseModel):
    waiting_songs: int
    waiting_albums: int
    current: str | None  # the album folder being worked on
    held: str | None  # why the line is standing still
    counts: dict[str, int]  # outcome -> albums
    recent: list[LidarrRequestResponse]  # the latest outcomes, newest first


class LidarrLineStopResponse(BaseModel):
    removed: int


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
    """Send albums from the re-acquire list to Lidarr, before the rest of the line; every flagged song of each goes."""
    try:
        accepted = await asyncio.to_thread(service.reacquire, body.album_ids)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    return LidarrReacquireResponse(albums=accepted.albums, songs=accepted.songs)


@router.post(
    "/reacquire/all", dependencies=[Depends(verify_session)], response_model=LidarrReacquireResponse, status_code=202
)
async def reacquire_all(
    body: LidarrReacquireAllRequest, service: Annotated[LidarrFacade, Depends(get_lidarr_service)]
) -> LidarrReacquireResponse:
    """Put a whole re-acquire group (or its songs matching a search) in line with the rest of their albums."""
    try:
        accepted = await asyncio.to_thread(service.reacquire_all, body.reason, body.search)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    return LidarrReacquireResponse(albums=accepted.albums, songs=accepted.songs)


@router.get("/line", dependencies=[Depends(verify_session)], response_model=LidarrLineResponse)
async def get_line(service: Annotated[LidarrFacade, Depends(get_lidarr_service)]) -> LidarrLineResponse:
    """How many songs wait to be sent to Lidarr, what is being worked on, and what became of the latest ones."""
    line = await asyncio.to_thread(service.line)
    return LidarrLineResponse(
        waiting_songs=line.waiting_songs,
        waiting_albums=line.waiting_albums,
        current=line.current,
        held=line.held,
        counts=line.counts,
        recent=[
            LidarrRequestResponse(song_id=token, outcome=r.outcome, detail=r.detail, requested_at=r.requested_at)
            for token, r in line.recent
        ],
    )


@router.post("/line/stop", dependencies=[Depends(verify_session)], response_model=LidarrLineStopResponse)
async def stop_line(service: Annotated[LidarrFacade, Depends(get_lidarr_service)]) -> LidarrLineStopResponse:
    """Take every waiting song out of line; downloads Lidarr already started go on."""
    return LidarrLineStopResponse(removed=await asyncio.to_thread(service.stop_line))


@router.post("/flush", dependencies=[Depends(verify_session)], response_model=LidarrFlushResponse)
async def flush(service: Annotated[LidarrFacade, Depends(get_lidarr_service)]) -> LidarrFlushResponse:
    """Report the queued folders to Lidarr now instead of at the next pass."""
    try:
        reported = await asyncio.to_thread(service.flush)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    return LidarrFlushResponse(reported=reported)
