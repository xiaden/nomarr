"""Navidrome integration endpoints for web UI."""

import asyncio
import logging
from typing import TYPE_CHECKING, Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from nomarr.helpers.exceptions import MisconfiguredError, PlaylistQueryError
from nomarr.helpers.logging_helper import sanitize_exception_message
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.id_codec import decode_song_locator_or_400
from nomarr.interfaces.api.types.navidrome_types import (
    GeneratePlaylistResponse,
    GenerateTemplateFilesRequest,
    GenerateTemplateFilesResponse,
    GetTemplateSummaryResponse,
    NavidromeConfigResponse,
    NavidromeStatusResponse,
    PersonalPlaylistsRequest,
    PingResponse,
    PlaylistDescriptorEntry,
    PlaylistGenerateRequest,
    PlaylistPreviewRequest,
    PlaylistPreviewResponse,
    PreviewTagStatsResponse,
    PushStaticPlaylistResponse,
    StaticPlaylistRequest,
    StaticPlaylistResponse,
    TagValuesResponse,
    TrackDescriptorResponse,
    TriggerPersonalPlaylistsResponse,
)
from nomarr.interfaces.api.web.dependencies import get_navidrome_service

logger = logging.getLogger(__name__)
if TYPE_CHECKING:
    from nomarr.facades.navidrome import NavidromeFacade
router = APIRouter(prefix="/navidrome", tags=["Navidrome"])


@router.get("/preview", dependencies=[Depends(verify_session)])
async def web_navidrome_preview(
    navidrome_service: Annotated["NavidromeFacade", Depends(get_navidrome_service)],
) -> PreviewTagStatsResponse:
    """Get preview of tags for Navidrome config generation (web UI proxy)."""
    try:
        result_dto = await asyncio.to_thread(navidrome_service.preview_tag_stats)
        return PreviewTagStatsResponse.from_dto(result_dto)
    except Exception as e:
        logger.exception("[Web API] Error generating Navidrome preview")
        raise HTTPException(status_code=500, detail=sanitize_exception_message(e, "Failed to generate preview")) from e


@router.get("/tag-value", dependencies=[Depends(verify_session)])
async def web_navidrome_tag_values(
    name: str,
    navidrome_service: Annotated["NavidromeFacade", Depends(get_navidrome_service)],
) -> TagValuesResponse:
    """Get distinct values for a specific tag name."""
    try:
        values = await asyncio.to_thread(navidrome_service.get_tag_values, name)
        return TagValuesResponse(name=name, values=values)
    except Exception as e:
        logger.exception("[Web API] Error fetching tag values")
        raise HTTPException(status_code=500, detail=sanitize_exception_message(e, "Failed to fetch tag values")) from e


@router.get("/config", dependencies=[Depends(verify_session)])
async def web_navidrome_config(
    navidrome_service: Annotated["NavidromeFacade", Depends(get_navidrome_service)],
) -> NavidromeConfigResponse:
    """Generate Navidrome TOML configuration (web UI proxy)."""
    try:
        toml_config = await asyncio.to_thread(navidrome_service.generate_navidrome_config)
        return NavidromeConfigResponse.from_toml(toml_config)
    except Exception as e:
        logger.exception("[Web API] Error generating Navidrome config")
        raise HTTPException(status_code=500, detail=sanitize_exception_message(e, "Failed to generate config")) from e


@router.post("/playlist/preview", dependencies=[Depends(verify_session)])
async def web_navidrome_playlist_preview(
    request: PlaylistPreviewRequest, navidrome_service: Annotated["NavidromeFacade", Depends(get_navidrome_service)]
) -> PlaylistPreviewResponse:
    """Preview Smart Playlist query results."""
    try:
        result_dto = await asyncio.to_thread(
            navidrome_service.preview_playlist,
            query=request.query,
            preview_limit=request.preview_limit,
        )
        return PlaylistPreviewResponse.from_dto(result_dto)
    except PlaylistQueryError:
        raise HTTPException(status_code=400, detail="Invalid playlist query") from None
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("[Web API] Error previewing playlist")
        raise HTTPException(status_code=500, detail=sanitize_exception_message(e, "Failed to preview playlist")) from e


@router.post("/playlist/generate", dependencies=[Depends(verify_session)])
async def web_navidrome_playlist_generate(
    request: PlaylistGenerateRequest, navidrome_service: Annotated["NavidromeFacade", Depends(get_navidrome_service)]
) -> GeneratePlaylistResponse:
    """Generate Navidrome Smart Playlist (.nsp) from query."""
    try:
        result_dto = await asyncio.to_thread(
            navidrome_service.generate_playlist,
            query=request.query,
            playlist_name=request.playlist_name,
            comment=request.comment,
            sort=request.sort,
            limit=request.limit,
        )
        return GeneratePlaylistResponse.from_dto(result_dto)
    except PlaylistQueryError:
        raise HTTPException(status_code=400, detail="Invalid playlist query") from None
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("[Web API] Error generating playlist")
        raise HTTPException(status_code=500, detail=sanitize_exception_message(e, "Failed to generate playlist")) from e


@router.get("/template", dependencies=[Depends(verify_session)])
async def web_navidrome_templates_list(
    navidrome_service: Annotated["NavidromeFacade", Depends(get_navidrome_service)],
) -> GetTemplateSummaryResponse:
    """Get list of all available playlist templates."""
    try:
        result_dto = await asyncio.to_thread(navidrome_service.get_template_summary)
        return GetTemplateSummaryResponse.from_dto(result_dto)
    except Exception as e:
        logger.exception("[Web API] Error listing templates")
        raise HTTPException(status_code=500, detail=sanitize_exception_message(e, "Failed to list templates")) from e


@router.post("/template", dependencies=[Depends(verify_session)])
async def web_navidrome_templates_generate(
    _request: GenerateTemplateFilesRequest,
    navidrome_service: Annotated["NavidromeFacade", Depends(get_navidrome_service)],
) -> GenerateTemplateFilesResponse:
    """Generate all playlist templates as a batch."""
    try:
        result_dto = await asyncio.to_thread(
            navidrome_service.generate_template_files,
        )
        return GenerateTemplateFilesResponse(files_generated=result_dto.files_generated)
    except Exception as e:
        logger.exception("[Web API] Error generating templates")
        raise HTTPException(
            status_code=500, detail=sanitize_exception_message(e, "Failed to generate templates")
        ) from e


@router.post("/playlist/static", dependencies=[Depends(verify_session)])
async def web_navidrome_static_playlist(
    request: StaticPlaylistRequest, navidrome_service: Annotated["NavidromeFacade", Depends(get_navidrome_service)]
) -> StaticPlaylistResponse:
    """Generate a static M3U playlist from a list of SongLocator tokens."""
    try:
        for fid in request.file_ids:
            decode_song_locator_or_400(fid)
        result_dto = await asyncio.to_thread(
            navidrome_service.generate_static_playlist,
            file_ids=list(request.file_ids),
            playlist_name=request.playlist_name,
        )
        return StaticPlaylistResponse.from_dto(result_dto)
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("[Web API] Error generating static playlist")
        raise HTTPException(
            status_code=500, detail=sanitize_exception_message(e, "Failed to generate static playlist")
        ) from e


@router.post("/playlist/push", dependencies=[Depends(verify_session)])
async def web_navidrome_push_playlist(
    request: StaticPlaylistRequest,
    navidrome_service: Annotated["NavidromeFacade", Depends(get_navidrome_service)],
) -> PushStaticPlaylistResponse:
    """Resolve opaque ``nom1`` SongLocator tokens to portable track descriptors for plugin-side playlist push.

    Returns track descriptors that the Navidrome plugin can use to resolve
    to Navidrome mediafile IDs and push as a playlist on its side.
    """
    try:
        for fid in request.file_ids:
            decode_song_locator_or_400(fid)
        file_ids = list(request.file_ids)
        descriptor_map = await asyncio.to_thread(
            navidrome_service.resolve_files_to_descriptors,
            file_ids,
        )
        songs = [TrackDescriptorResponse(**descriptor_map[fid]) for fid in file_ids if fid in descriptor_map]
        return PushStaticPlaylistResponse(
            playlist_name=request.playlist_name,
            songs=songs,
            track_count=len(songs),
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("[Web API] Error resolving playlist descriptors")
        raise HTTPException(
            status_code=500, detail=sanitize_exception_message(e, "Failed to resolve playlist descriptors")
        ) from e


@router.post("/sync-song", dependencies=[Depends(verify_session)])
async def web_navidrome_sync_songs(
    _navidrome_service: Annotated["NavidromeFacade", Depends(get_navidrome_service)],
) -> None:
    """Removed: backend Navidrome song-map sync no longer exists. Returns 410 Gone. Use plugin-backed descriptor flows."""
    raise HTTPException(
        status_code=410,
        detail=(
            "Backend Navidrome song-map sync has been removed for playlist/recommendation output paths. "
            "Use plugin-backed descriptor flows."
        ),
    )


@router.post("/generate-personal-playlists", dependencies=[Depends(verify_session)])
async def web_generate_personal_playlists(
    request: PersonalPlaylistsRequest,
    navidrome_service: Annotated["NavidromeFacade", Depends(get_navidrome_service)],
) -> TriggerPersonalPlaylistsResponse:
    """Generate personal playlists and return portable track descriptors.

    Accepts play history from the Navidrome plugin and returns playlists
    with track descriptors the plugin resolves to Navidrome mediafile IDs.
    """
    from nomarr.helpers.dto.navidrome_dto import TrackPlayData

    top_plays: list[TrackPlayData] = [
        TrackPlayData(
            file_id=p.file_id,
            playcount=p.playcount,
            last_played=p.last_played,
        )
        for p in request.top_plays
    ]

    try:
        gen_result = await asyncio.to_thread(navidrome_service.generate_personal_playlists, top_plays)

        if gen_result.status != "ok":
            return TriggerPersonalPlaylistsResponse(
                status=gen_result.status,
                message=gen_result.message,
                playlists=[],
            )

        all_file_ids = list({fid for playlist in gen_result.playlists for fid in playlist["file_ids"]})
        descriptor_map: dict[str, Any] = (
            await asyncio.to_thread(navidrome_service.resolve_files_to_descriptors, all_file_ids)
            if all_file_ids
            else {}
        )

        return TriggerPersonalPlaylistsResponse(
            status=gen_result.status,
            message=gen_result.message,
            playlists=[
                PlaylistDescriptorEntry(
                    playlist_name=playlist["playlist_name"],
                    playlist_type=playlist.get("playlist_type", ""),
                    songs=[
                        TrackDescriptorResponse(**descriptor_map[fid])
                        for fid in playlist["file_ids"]
                        if fid in descriptor_map
                    ],
                    track_count=len([fid for fid in playlist["file_ids"] if fid in descriptor_map]),
                )
                for playlist in gen_result.playlists
            ],
        )
    except MisconfiguredError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("[Web API] Error generating personal playlists")
        raise HTTPException(
            status_code=500, detail=sanitize_exception_message(e, "Failed to generate personal playlists")
        ) from e


@router.post("/ping", response_model=PingResponse, dependencies=[Depends(verify_session)])
async def navidrome_ping(
    navidrome_service: Annotated["NavidromeFacade", Depends(get_navidrome_service)],
) -> PingResponse:
    """Test connectivity to the Navidrome server."""
    ok, error = await asyncio.to_thread(navidrome_service.ping)
    return PingResponse(ok=ok, error=error or None)


@router.get("/status", response_model=NavidromeStatusResponse, dependencies=[Depends(verify_session)])
async def navidrome_status(
    navidrome_service: Annotated["NavidromeFacade", Depends(get_navidrome_service)],
) -> NavidromeStatusResponse:
    """Check whether Navidrome integration is configured (no connection attempt)."""
    configured = navidrome_service.is_navidrome_configured()
    return NavidromeStatusResponse(configured=configured)
