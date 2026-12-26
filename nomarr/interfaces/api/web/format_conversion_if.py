"""Format conversion endpoints (Curate → Formats): dry run, start/cancel/status, tag clean, re-acquire list."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import asdict
from typing import TYPE_CHECKING, Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from nomarr.facades.format_conversion import (
    FormatConversionFacade,
)
from nomarr.facades.library import LibraryFacade
from nomarr.helpers.dto.format_conversion_dto import ConversionResult, TagCleanResult
from nomarr.helpers.exceptions import LibraryOperationConflict
from nomarr.helpers.logging_helper import sanitize_exception_message
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.id_codec import decode_library_name
from nomarr.interfaces.api.web.dependencies import get_format_conversion_service, get_library_service

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.library_dataclass import Library

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/format-conversion", tags=["Format Conversion"])


class ConversionPlanGroupResponse(BaseModel):
    source: str
    lossless: bool
    action: str
    reason: str
    songs: int
    bytes_now: int
    bytes_after: int
    reacquire: int


class ConversionPlanFileResponse(BaseModel):
    path: str
    source: str
    estimated_kbps: int | None
    bytes_now: int
    bytes_after: int
    reacquire: str | None


class ConversionPlanResponse(BaseModel):
    target: str
    songs: int
    convert: int
    skip: int
    bytes_now: int
    bytes_after: int
    reacquire: int
    groups: list[ConversionPlanGroupResponse]
    files: list[ConversionPlanFileResponse]
    files_truncated: bool


class ConversionTargetRequest(BaseModel):
    library: str  # URL-encoded natural library name, as library routes take it
    folder: str | None = None  # library-relative folder; blank = the whole library


class ConversionLibraryRequest(BaseModel):
    library: str


class ConversionStartResponse(BaseModel):
    task_id: str


class ConversionCancelResponse(BaseModel):
    cancelled: bool


class ConversionFailureResponse(BaseModel):
    path: str
    reason: str


class ConversionResultResponse(BaseModel):
    songs: int
    converted: int
    skipped: int
    failed: int
    busy: int
    flagged: int
    recorded: int
    bytes_before: int
    bytes_after: int
    skip_reasons: dict[str, int]
    failures: list[ConversionFailureResponse]
    cancelled: bool


class ConversionProgressResponse(BaseModel):
    total: int | None = None
    done: int | None = None
    current: str | None = None
    converted: int | None = None
    skipped: int | None = None
    failed: int | None = None
    flagged: int | None = None
    folder: str | None = None
    target: str | None = None
    started_at: int | None = None
    kind: str | None = None
    cleaned: int | None = None


class TagCleanResultResponse(BaseModel):
    files: int
    cleaned: int
    skipped: int
    failed: int
    busy: int
    removed: dict[str, int]
    renamed: int
    failures: list[ConversionFailureResponse]
    cancelled: bool


class ConversionStatusResponse(BaseModel):
    running: bool
    kind: str | None  # "convert" or "clean": the running or last job
    progress: ConversionProgressResponse
    result: ConversionResultResponse | None  # the last conversion's
    clean_result: TagCleanResultResponse | None  # the last tag clean's
    error: str | None


class ReacquireSongResponse(BaseModel):
    file_id: str
    title: str
    artist: str
    album: str
    path: str
    source: str | None
    outcome: str | None  # what became of sending it to Lidarr; null when never sent
    detail: str | None


class ReacquireAlbumResponse(BaseModel):
    album_id: str  # nom1 SongLocator token naming the album: send it to Lidarr, or dismiss it, with this
    folder_key: str  # unique per library and folder, and the same when the album's first song is dismissed: lists key albums by it
    name: str
    artist: str
    songs: list[ReacquireSongResponse]  # the album's songs flagged for the group's reason


class ReacquireGroupResponse(BaseModel):
    reason: str
    albums: list[ReacquireAlbumResponse]
    total_albums: int
    total_songs: int
    sendable_albums: int  # albums of this group that can be sent to Lidarr
    sendable_songs: int


class ReacquireResponse(BaseModel):
    groups: list[ReacquireGroupResponse]
    left_out_songs: int  # marked "no better copy" and left off the list; 0 when the setting is off


class ReacquireDismissRequest(BaseModel):
    song_id: str  # nom1 SongLocator token


class ReacquireDismissAlbumRequest(BaseModel):
    album_id: str  # nom1 SongLocator token of a song of the album


class ReacquireDismissResponse(BaseModel):
    changed_songs: int


async def _library(library_service: LibraryFacade, raw_name: str) -> Library:
    library = await asyncio.to_thread(library_service.get_library_by_name, decode_library_name(raw_name))
    if library is None:
        raise HTTPException(status_code=404, detail="Library not found")
    return library


def _conflict(error: LibraryOperationConflict) -> HTTPException:
    return HTTPException(
        status_code=409,
        detail={
            "code": "LIBRARY_OPERATION_CONFLICT",
            "operation": error.operation,
            "scan_state": error.scan_state,
            "tag_write_state": error.tag_write_state,
            "not_hydrated_count": error.not_hydrated_count,
        },
    )


@router.get("/plan", dependencies=[Depends(verify_session)], response_model=ConversionPlanResponse)
async def get_plan(
    service: Annotated[FormatConversionFacade, Depends(get_format_conversion_service)],
    library_service: Annotated[LibraryFacade, Depends(get_library_service)],
    library: Annotated[str, Query(description="URL-encoded library name")],
    folder: Annotated[str | None, Query(description="Library-relative folder")] = None,
) -> ConversionPlanResponse:
    """Dry run: what converting the library (or folder) under the current settings would do."""
    target = await _library(library_service, library)
    try:
        plan = await asyncio.to_thread(service.plan, target, folder)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    except Exception as e:
        logger.exception("[Web API] Error planning format conversion")
        raise HTTPException(status_code=500, detail=sanitize_exception_message(e, "Failed to plan")) from e
    return ConversionPlanResponse.model_validate(asdict(plan))


@router.post("/start", dependencies=[Depends(verify_session)], response_model=ConversionStartResponse, status_code=202)
async def start_conversion(
    body: ConversionTargetRequest,
    service: Annotated[FormatConversionFacade, Depends(get_format_conversion_service)],
    library_service: Annotated[LibraryFacade, Depends(get_library_service)],
) -> ConversionStartResponse:
    """Start converting the library (or folder). Originals are deleted once each converted file is in place."""
    target = await _library(library_service, body.library)
    try:
        task_id = await asyncio.to_thread(service.start, target, body.folder)
    except LibraryOperationConflict as e:
        raise _conflict(e) from None
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    except Exception as e:
        logger.exception("[Web API] Error starting format conversion")
        raise HTTPException(status_code=500, detail=sanitize_exception_message(e, "Failed to start")) from e
    return ConversionStartResponse(task_id=task_id)


@router.post(
    "/clean-tags", dependencies=[Depends(verify_session)], response_model=ConversionStartResponse, status_code=202
)
async def start_tag_clean(
    body: ConversionTargetRequest,
    service: Annotated[FormatConversionFacade, Depends(get_format_conversion_service)],
    library_service: Annotated[LibraryFacade, Depends(get_library_service)],
) -> ConversionStartResponse:
    """Start removing other containers' fields (major_brand, iTunSMPB…) from the library's (or folder's) file tags."""
    target = await _library(library_service, body.library)
    try:
        task_id = await asyncio.to_thread(service.clean_tags, target, body.folder)
    except LibraryOperationConflict as e:
        raise _conflict(e) from None
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    except Exception as e:
        logger.exception("[Web API] Error starting tag clean")
        raise HTTPException(status_code=500, detail=sanitize_exception_message(e, "Failed to start")) from e
    return ConversionStartResponse(task_id=task_id)


@router.post("/cancel", dependencies=[Depends(verify_session)], response_model=ConversionCancelResponse)
async def cancel_conversion(
    body: ConversionLibraryRequest,
    service: Annotated[FormatConversionFacade, Depends(get_format_conversion_service)],
    library_service: Annotated[LibraryFacade, Depends(get_library_service)],
) -> ConversionCancelResponse:
    """Stop the library's conversion once the files being encoded right now are done."""
    target = await _library(library_service, body.library)
    return ConversionCancelResponse(cancelled=await asyncio.to_thread(service.cancel, target))


@router.get("/status", dependencies=[Depends(verify_session)], response_model=ConversionStatusResponse)
async def get_status(
    service: Annotated[FormatConversionFacade, Depends(get_format_conversion_service)],
    library_service: Annotated[LibraryFacade, Depends(get_library_service)],
    library: Annotated[str, Query(description="URL-encoded library name")],
) -> ConversionStatusResponse:
    """Whether a conversion is running for the library, its progress, and the last run's result."""
    target = await _library(library_service, library)
    status = await asyncio.to_thread(service.status, target)
    result = status["result"]
    progress = ConversionProgressResponse.model_validate(status["progress"])
    return ConversionStatusResponse(
        running=status["running"],
        kind=progress.kind,
        progress=progress,
        result=ConversionResultResponse.model_validate(asdict(result))
        if isinstance(result, ConversionResult)
        else None,
        clean_result=TagCleanResultResponse.model_validate(asdict(result))
        if isinstance(result, TagCleanResult)
        else None,
        error=status["error"],
    )


@router.get("/reacquire", dependencies=[Depends(verify_session)], response_model=ReacquireResponse)
async def list_reacquire(
    service: Annotated[FormatConversionFacade, Depends(get_format_conversion_service)],
    limit: Annotated[int, Query(ge=1, le=2000, description="Albums listed per reason (one page)")] = 500,
    offset: Annotated[int, Query(ge=0, description="Albums skipped per reason, by folder")] = 0,
    reason: Annotated[str | None, Query(description="Only this reason's group")] = None,
    search: Annotated[
        str, Query(max_length=200, description="Only songs with every word in their path, title, artist or album")
    ] = "",
) -> ReacquireResponse:
    """Songs flagged for re-acquiring, by reason and album; page with offset to reach every album."""
    groups = await asyncio.to_thread(service.reacquire, limit, offset=offset, reason=reason, search=search)
    left_out = await asyncio.to_thread(service.left_out_songs)
    return ReacquireResponse.model_validate({"groups": [asdict(g) for g in groups], "left_out_songs": left_out})


@router.post("/reacquire/dismiss", dependencies=[Depends(verify_session)], response_model=ReacquireDismissResponse)
async def dismiss_reacquire(
    body: ReacquireDismissRequest,
    service: Annotated[FormatConversionFacade, Depends(get_format_conversion_service)],
) -> ReacquireDismissResponse:
    """Keep a flagged song as it is: its re-acquire flag comes off."""
    try:
        changed_songs = await asyncio.to_thread(service.dismiss_reacquire, body.song_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    return ReacquireDismissResponse(changed_songs=changed_songs)


@router.post(
    "/reacquire/dismiss-album", dependencies=[Depends(verify_session)], response_model=ReacquireDismissResponse
)
async def dismiss_reacquire_album(
    body: ReacquireDismissAlbumRequest,
    service: Annotated[FormatConversionFacade, Depends(get_format_conversion_service)],
) -> ReacquireDismissResponse:
    """Keep a flagged album as it is: the re-acquire flag comes off every flagged song in its folder."""
    try:
        changed_songs = await asyncio.to_thread(service.dismiss_reacquire_album, body.album_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    return ReacquireDismissResponse(changed_songs=changed_songs)
