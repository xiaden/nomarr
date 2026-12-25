"""Playlist import endpoints for web UI.

Converts streaming playlist URLs (Spotify, Deezer) to local M3U playlists.
"""

import asyncio
import logging
from typing import TYPE_CHECKING, Annotated

from fastapi import APIRouter, Depends, HTTPException

from nomarr.helpers.exceptions import PlaylistConversionError
from nomarr.helpers.logging_helper import sanitize_exception_message
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.types.playlist_import_types import (
    ConvertPlaylistRequest,
    ConvertPlaylistResponse,
    SpotifyCredentialsStatusResponse,
)
from nomarr.interfaces.api.web.dependencies import get_library_service, get_playlist_import_service

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from nomarr.facades.library import LibraryFacade
    from nomarr.facades.playlist_import import PlaylistImportFacade
    from nomarr.helpers.dataclasses.library_dataclass import Library

router = APIRouter(prefix="/playlist-import", tags=["Playlist Import"])


@router.post("/convert", dependencies=[Depends(verify_session)])
async def web_convert_playlist(
    request: ConvertPlaylistRequest,
    playlist_service: Annotated[PlaylistImportFacade, Depends(get_playlist_import_service)],
    library_service: Annotated[LibraryFacade, Depends(get_library_service)],
) -> ConvertPlaylistResponse:
    """Convert a streaming playlist URL to local M3U playlist.

    Accepts Spotify or Deezer playlist URLs and returns:
    - M3U file content ready to save
    - Match statistics
    - Unmatched and ambiguous tracks for review

    Note: Spotify requires credentials configured (`spotify_client_id`/`secret`).
    Deezer works immediately (public API).
    """
    try:
        library: Library | None = None
        if request.library_id:
            library = await asyncio.to_thread(library_service.get_library_by_name, request.library_id)
            if library is None:
                raise HTTPException(status_code=422, detail="Unknown library")
        result_dto = await asyncio.to_thread(
            playlist_service.convert_playlist,
            playlist_url=request.playlist_url,
            library=library,
        )
        return ConvertPlaylistResponse.from_dto(result_dto)

    except HTTPException:
        raise
    except PlaylistConversionError as e:
        # User-facing error (bad URL, API failure, etc.); its cause is only for the log.
        logger.warning("[Web API] Playlist import refused", exc_info=e)
        raise HTTPException(status_code=400, detail=str(e)) from None

    except Exception as e:
        logger.exception("[Web API] Error converting playlist")
        raise HTTPException(
            status_code=500,
            detail=sanitize_exception_message(e, "Failed to convert playlist"),
        ) from e


@router.get("/spotify-status", dependencies=[Depends(verify_session)])
async def web_spotify_credentials_status(
    playlist_service: Annotated[PlaylistImportFacade, Depends(get_playlist_import_service)],
) -> SpotifyCredentialsStatusResponse:
    """Check if Spotify credentials are configured.

    Returns configuration status. If not configured, only Deezer playlists
    can be converted.
    """
    has_creds = playlist_service.has_spotify_credentials()

    return SpotifyCredentialsStatusResponse(
        configured=has_creds,
        message=(
            "Spotify credentials configured - ready to convert Spotify playlists"
            if has_creds
            else "Spotify credentials not configured. "
            "Set spotify_client_id and spotify_client_secret in config to enable Spotify."
        ),
    )
