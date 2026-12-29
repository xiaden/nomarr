"""Bulk export of analysed songs.  Routes: /api/v1/export."""

from __future__ import annotations

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from nomarr.facades.training_export import TrainingExportFacade
from nomarr.helpers.constants.training_export import TRAINING_EXPORT_PAGE_DEFAULT, TRAINING_EXPORT_PAGE_MAX
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.interfaces.api.auth import verify_key
from nomarr.interfaces.api.id_codec import decode_song_locator_or_400
from nomarr.interfaces.api.types.export_types import ExportSongsResponse
from nomarr.interfaces.api.web.dependencies import get_training_export_service

router = APIRouter(prefix="/v1/export", tags=["export"])


@router.get("/songs", dependencies=[Depends(verify_key)])
async def export_songs(
    export_service: Annotated[TrainingExportFacade, Depends(get_training_export_service)],
    limit: Annotated[int, Query(ge=1, le=TRAINING_EXPORT_PAGE_MAX)] = TRAINING_EXPORT_PAGE_DEFAULT,
    cursor: str | None = None,
) -> ExportSongsResponse:
    """A page of every analysed song with its whole-song vectors. Read only. Needs the API key."""
    after = None
    if cursor is not None:
        position = decode_song_locator_or_400(cursor)
        after = SongIdentity(library=LibraryIdentity(library_uuid=position.library_uuid), normalized_path=position.path)
    page = await asyncio.to_thread(export_service.page, after, limit)
    return await asyncio.to_thread(ExportSongsResponse.from_dto, page)
