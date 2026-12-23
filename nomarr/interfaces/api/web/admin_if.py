"""Admin endpoints for web UI: server restart and maintenance actions."""

import asyncio
import logging
import os
import sys
from typing import TYPE_CHECKING, Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from nomarr.helpers.exceptions import LibraryOperationConflict
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web.dependencies import get_tagging_service

if TYPE_CHECKING:
    from nomarr.facades.tagging import TaggingFacade

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["Admin"])
_RESTART_TASKS: set = set()


class RestartResponse(BaseModel):
    """Response for restart operation."""

    status: str
    message: str


@router.post("/restart", dependencies=[Depends(verify_session)])
async def web_admin_restart() -> RestartResponse:
    """Restart the API server (useful after config changes)."""
    logger.info("[Web API] Restart requested - restarting server...")

    async def do_restart() -> None:
        """Delay long enough to send the HTTP response, then restart in-place.

        Call `application.stop()` first so worker processes and background tasks shut down
        cleanly before `os.execv()` replaces this process image with a fresh interpreter,
        preserving the current PID.
        """
        await asyncio.sleep(1)
        logger.info("[Web API] Shutting down before restart")
        from nomarr.app import application

        try:
            application.stop()
        except Exception:
            # A failed stop must not leave the server half shut down and never restarted.
            logger.exception("[Web API] Stopping the application failed; restarting anyway")
        logger.info("[Web API] Executing restart now")
        os.execv(sys.executable, [sys.executable, *sys.argv])

    task = asyncio.create_task(do_restart())
    _RESTART_TASKS.add(task)
    task.add_done_callback(_RESTART_TASKS.discard)
    return RestartResponse(
        status="success", message="API server is restarting... Please refresh the page in a few seconds."
    )


class CleanNomTagsPreviewResponse(BaseModel):
    """What a nom-tag clean would remove."""

    assignments: int
    songs: int


class CleanNomTagsResponse(BaseModel):
    """What a nom-tag clean removed."""

    removed_song_tags: int
    changed_songs: int
    removed_tags: int


@router.get("/clean-nom-tags", dependencies=[Depends(verify_session)])
async def preview_clean_nom_tags(
    tagging_service: Annotated[TaggingFacade, Depends(get_tagging_service)],
) -> CleanNomTagsPreviewResponse:
    """Count the ``nom:`` tags a clean would remove (tags Nomarr did not generate)."""
    preview = await asyncio.to_thread(tagging_service.preview_clean_nom_tags)
    return CleanNomTagsPreviewResponse(assignments=preview.assignments, songs=preview.songs)


@router.post("/clean-nom-tags", dependencies=[Depends(verify_session)])
async def clean_nom_tags(
    tagging_service: Annotated[TaggingFacade, Depends(get_tagging_service)],
) -> CleanNomTagsResponse:
    """Remove ``nom:`` tags Nomarr did not generate and queue those files for a tag rewrite."""
    try:
        result = await asyncio.to_thread(tagging_service.clean_nom_tags)
    except LibraryOperationConflict as e:
        raise HTTPException(status_code=409, detail="A tag write is running; try again when it finishes.") from e
    return CleanNomTagsResponse(
        removed_song_tags=result.removed_song_tags,
        changed_songs=result.changed_songs,
        removed_tags=result.removed_tags,
    )
