"""Text search: find songs by a typed description of how they sound (web UI).

Auth: session token (verify_session).
"""

from __future__ import annotations

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from nomarr.facades.text_search import TextSearchFacade, TextSearchUnavailableError
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.types.text_search_types import (
    TextSearchBackfillStarted,
    TextSearchRequest,
    TextSearchResponse,
    TextSearchSong,
    TextSearchStatus,
)
from nomarr.interfaces.api.web.dependencies import get_text_search_service

router = APIRouter(prefix="/text-search", tags=["Text search"])

Service = Annotated[TextSearchFacade, Depends(get_text_search_service)]


@router.get("/status", dependencies=[Depends(verify_session)])
async def text_search_status(service: Service) -> TextSearchStatus:
    """Whether text search is installed and ready, and how far the song vectors are."""
    return TextSearchStatus(**await asyncio.to_thread(service.status))


@router.post("/backfill", dependencies=[Depends(verify_session)])
async def text_search_backfill(service: Service) -> TextSearchBackfillStarted:
    """Build: make the missing song vectors now, and from then on keep them up to date by itself (mode on)."""
    return TextSearchBackfillStarted(started=await asyncio.to_thread(service.start_backfill))


@router.post("/backfill/stop", dependencies=[Depends(verify_session)])
async def text_search_backfill_stop(service: Service) -> TextSearchBackfillStarted:
    """Stop: end the running backfill after the song it is on; nothing starts by itself until the next Build."""
    await asyncio.to_thread(service.stop_backfill)
    return TextSearchBackfillStarted(started=False)


@router.post("", dependencies=[Depends(verify_session)])
async def text_search(body: TextSearchRequest, service: Service) -> TextSearchResponse:
    """The songs whose sound is closest to the description, best first."""
    try:
        results = await asyncio.to_thread(service.search, body.query, body.limit, body.mood)
    except TextSearchUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error)) from None
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None
    return TextSearchResponse(songs=[TextSearchSong(**row) for row in results])
