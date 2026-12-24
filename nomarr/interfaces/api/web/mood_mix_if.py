"""Mood mixes: songs with the same kind of a mood as a seed song, or with the most of a mood (web UI).

Auth: session token (verify_session).
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Annotated, cast

from fastapi import APIRouter, Depends, HTTPException

from nomarr.facades.library import LibraryFacade  # FastAPI resolves Annotated[...] at route registration
from nomarr.facades.mood_mix import MoodMixFacade, MoodMixUnavailableError
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.types.mood_mix_types import (
    MoodMixRebuildStarted,
    MoodMixRequest,
    MoodMixResponse,
    MoodMixSong,
    MoodMixStatus,
)
from nomarr.interfaces.api.web.dependencies import get_library_service, get_mood_mix_service, resolve_song_locator

if TYPE_CHECKING:
    from nomarr.interfaces.api.types.mood_mix_types import MoodName

router = APIRouter(prefix="/mood-mix", tags=["Mood mix"])

Service = Annotated[MoodMixFacade, Depends(get_mood_mix_service)]
Library = Annotated[LibraryFacade, Depends(get_library_service)]


@router.get("/status", dependencies=[Depends(verify_session)])
async def mood_mix_status(service: Service) -> MoodMixStatus:
    """State of the mood mix index (ready, out of date, building, failed), and the moods a mix can be made for."""
    state = await asyncio.to_thread(service.status)
    return MoodMixStatus(moods=cast("list[MoodName]", list(service.moods)), **state)


@router.post("/rebuild", dependencies=[Depends(verify_session)])
async def mood_mix_rebuild(service: Service) -> MoodMixRebuildStarted:
    """Build the mood mix index now (it also builds itself when missing or out of date)."""
    return MoodMixRebuildStarted(started=await asyncio.to_thread(service.rebuild))


@router.post("", dependencies=[Depends(verify_session)])
async def mood_mix(body: MoodMixRequest, service: Service, library: Library) -> MoodMixResponse:
    """Songs carrying the mood: closest to the seed's kind of it first, or without a seed the ones with most of it."""
    try:
        if body.file_id is None:
            strongest = await asyncio.to_thread(service.strongest_songs, body.mood, body.count, body.seasonal_songs)
            return MoodMixResponse(
                songs=[_song(d["nomarr_file_key"], d["title"], d["artist"], d["album"]) for d in strongest]
            )
        seed = await resolve_song_locator(library, body.file_id)
        results = await asyncio.to_thread(service.mix_for_locator, seed, body.mood, body.count, body.seasonal_songs)
    except MoodMixUnavailableError as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None
    return MoodMixResponse(
        songs=[_song(r["nomarr_file_key"], r["title"], r["artist"], r["album"], r["score"]) for r in results]
    )


def _song(file_id: str | None, title: str, artist: str, album: str, score: float | None = None) -> MoodMixSong:
    return MoodMixSong(file_id=file_id, title=title, artist=artist, album=album, score=score)
