"""Song path and song alchemy: playlists made by moving through the sound space (web UI).

Auth: session token (verify_session).
"""

from __future__ import annotations

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from nomarr.facades.library import LibraryFacade  # FastAPI resolves Annotated[...] at route registration
from nomarr.facades.song_mix import (
    SongMixFacade,
    SongMixResult,
    SongMixSeedError,
    SongMixUnavailableError,
    SongNotFoundError,
)
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.types.song_mix_types import (
    SongAlchemyRequest,
    SongMixBackbone,
    SongMixBackbones,
    SongMixResponse,
    SongMixSong,
    SongPathRequest,
)
from nomarr.interfaces.api.web.dependencies import get_library_service, get_song_mix_service, resolve_song_locator

router = APIRouter(prefix="/song-mix", tags=["Song path and alchemy"])

Service = Annotated[SongMixFacade, Depends(get_song_mix_service)]
Library = Annotated[LibraryFacade, Depends(get_library_service)]


def _response(results: list[SongMixResult], backbone_id: str) -> SongMixResponse:
    return SongMixResponse(
        backbone_id=backbone_id,
        songs=[
            SongMixSong(
                file_id=r["nomarr_file_key"], title=r["title"], artist=r["artist"], album=r["album"], score=r["score"]
            )
            for r in results
        ],
    )


def _refusal(error: Exception) -> HTTPException:
    """Map what the facade refuses with onto a status: 503 no index, 404 song not analysed, 400 the rest."""
    if isinstance(error, SongMixUnavailableError):
        return HTTPException(status_code=503, detail=str(error))
    if isinstance(error, SongMixSeedError | SongNotFoundError):
        return HTTPException(status_code=404, detail=str(error))
    return HTTPException(status_code=400, detail=str(error))


@router.get("/backbones", dependencies=[Depends(verify_session)])
async def song_mix_backbones(service: Service) -> SongMixBackbones:
    """The backbones with a searchable index and how many songs each covers; the default one."""
    found = await asyncio.to_thread(service.backbones)
    return SongMixBackbones(
        backbones=[SongMixBackbone(backbone_id=b.backbone_id, songs=b.songs) for b in found],
        default=service.default_backbone(),
    )


@router.post("/path", dependencies=[Depends(verify_session)])
async def song_path(body: SongPathRequest, service: Service, library: Library) -> SongMixResponse:
    """A playlist that walks from the start song to the end song through the sound space."""
    start = await resolve_song_locator(library, body.start_file_id)
    end = await resolve_song_locator(library, body.end_file_id)
    try:
        results = await asyncio.to_thread(service.path, start, end, body.length, body.backbone_id, body.seasonal_songs)
    except (SongMixUnavailableError, ValueError) as error:
        raise _refusal(error) from None
    return _response(results, body.backbone_id or service.default_backbone())


@router.post("/alchemy", dependencies=[Depends(verify_session)])
async def song_alchemy(body: SongAlchemyRequest, service: Service, library: Library) -> SongMixResponse:
    """A mix steered toward the songs to add and away from the songs to subtract."""
    added = [(await resolve_song_locator(library, s.file_id), s.weight) for s in body.add]
    subtracted = [(await resolve_song_locator(library, s.file_id), s.weight) for s in body.subtract]
    try:
        results = await asyncio.to_thread(
            service.alchemy, added, subtracted, body.count, body.backbone_id, body.seasonal_songs
        )
    except (SongMixUnavailableError, ValueError) as error:
        raise _refusal(error) from None
    return _response(results, body.backbone_id or service.default_backbone())
