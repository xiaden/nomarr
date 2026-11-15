"""Live status for the web UI over server-sent events."""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web.dependencies import get_pipeline_service
from nomarr.services.pipeline_svc import LibraryPipelineService

router = APIRouter(tags=["Events"])

_TICK_SECONDS = 1.0
_KEEPALIVE_TICKS = 15


@router.get("/events", dependencies=[Depends(verify_session)])
async def status_events(
    request: Request,
    pipeline: Annotated[LibraryPipelineService, Depends(get_pipeline_service)],
) -> StreamingResponse:
    """Stream ``status`` events: the full status snapshot, sent whenever it changes."""

    async def stream() -> AsyncIterator[str]:
        last: str | None = None
        quiet = 0
        while not await request.is_disconnected():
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
