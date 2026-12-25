"""Live status for the web UI over server-sent events."""

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from nomarr.interfaces.api.auth import session_check, verify_session
from nomarr.interfaces.api.web.dependencies import get_pipeline_service
from nomarr.services.pipeline_svc import LibraryPipelineService

router = APIRouter(tags=["Events"])

_TICK_SECONDS = 1.0
_KEEPALIVE_TICKS = 15
_SESSION_CHECK_TICKS = 5


@router.get("/events", dependencies=[Depends(verify_session)])
async def status_events(
    request: Request,
    pipeline: Annotated[LibraryPipelineService, Depends(get_pipeline_service)],
    session_valid: Annotated[Callable[[], bool], Depends(session_check)],
) -> StreamingResponse:
    """Stream ``status`` events: the full status snapshot, sent whenever it changes.

    The stream outlives the request that opened it, so it asks every few seconds whether the
    session still counts, and ends when the user signed out or the session expired.
    """

    async def stream() -> AsyncIterator[str]:
        last: str | None = None
        quiet = 0
        ticks = 0
        while not await request.is_disconnected():
            ticks += 1
            if ticks % _SESSION_CHECK_TICKS == 0 and not await asyncio.to_thread(session_valid):
                return
            payload = json.dumps(await asyncio.to_thread(pipeline.snapshot), sort_keys=True, default=str)
            if payload != last:
                last, quiet = payload, 0
                yield f"event: status\ndata: {payload}\n\n"
            else:
                quiet += 1
                if quiet >= _KEEPALIVE_TICKS:
                    quiet = 0
                    yield ": keepalive\n\n"
            await asyncio.sleep(_TICK_SECONDS)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
