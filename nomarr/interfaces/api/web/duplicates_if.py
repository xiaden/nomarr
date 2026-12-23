"""Duplicate song endpoints (Curate → Duplicates): list groups with evidence, keep both, remove the others."""

from __future__ import annotations

import asyncio
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from nomarr.facades.duplicates import DuplicatesFacade
from nomarr.helpers.constants.duplicates import GROUPS_PER_PAGE
from nomarr.helpers.exceptions import LibraryOperationConflict
from nomarr.helpers.song_locator_codec import encode_song_locator
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web.dependencies import get_duplicates_service

router = APIRouter(prefix="/duplicates", tags=["Duplicates"])


class DuplicateMemberResponse(BaseModel):
    file_id: str
    title: str
    artist: str
    album: str
    path: str
    file_size: int
    duration_seconds: float | None
    recording_id: str | None
    suggested_keeper: bool
    sound_similarity: float | None = Field(None, description="Cosine similarity to the suggested keeper, if known")
    sound_doubt: bool
    duration_diff_s: float | None


class DuplicateGroupResponse(BaseModel):
    strength: Literal["recording", "fingerprint", "sound"]
    evidence: list[Literal["recording", "fingerprint", "sound"]]
    members: list[DuplicateMemberResponse]
    truncated: int


class DuplicatesResponse(BaseModel):
    groups: list[DuplicateGroupResponse]
    total_groups: int
    total_extra_copies: int = Field(..., description="Songs beyond one per group, across every group")
    by_strength: dict[str, int]
    reviewed_groups: int
    sound_index_ready: bool


class KeepBothRequest(BaseModel):
    song_ids: list[str] = Field(..., min_length=2, max_length=200)


class KeepBothResponse(BaseModel):
    pairs: int


class RemoveRequest(BaseModel):
    keep_song_id: str
    remove_song_ids: list[str] = Field(..., min_length=1, max_length=200)


class RemoveFailureResponse(BaseModel):
    path: str
    reason: str


class RemoveResponse(BaseModel):
    removed: int
    failed: list[RemoveFailureResponse]


@router.get("", dependencies=[Depends(verify_session)], response_model=DuplicatesResponse)
async def list_duplicates(
    service: Annotated[DuplicatesFacade, Depends(get_duplicates_service)],
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = GROUPS_PER_PAGE,
    strength: Annotated[
        Literal["recording", "fingerprint", "sound"] | None,
        Query(description="Only groups whose strongest evidence is this"),
    ] = None,
    refresh: Annotated[bool, Query(description="Look again instead of using a scan under a minute old")] = False,
) -> DuplicatesResponse:
    """Groups of songs that are the same recording, strongest evidence first."""
    scan = await asyncio.to_thread(service.scan, fresh=refresh)
    counts: dict[str, int] = {}
    for g in scan.groups:
        counts[g.strength] = counts.get(g.strength, 0) + 1
    chosen = [g for g in scan.groups if strength is None or g.strength == strength]
    page = chosen[offset : offset + limit]
    return DuplicatesResponse(
        groups=[
            DuplicateGroupResponse(
                strength=g.strength,
                evidence=list(g.evidence),
                truncated=g.truncated,
                members=[
                    DuplicateMemberResponse(
                        file_id=encode_song_locator(m.song.song),
                        title=m.song.title,
                        artist=m.song.artist,
                        album=m.song.album,
                        path=m.song.path,
                        file_size=m.song.file_size,
                        duration_seconds=m.song.duration_seconds,
                        recording_id=m.song.recording_id,
                        suggested_keeper=m.suggested_keeper,
                        sound_similarity=m.sound_similarity,
                        sound_doubt=m.sound_doubt,
                        duration_diff_s=m.duration_diff_s,
                    )
                    for m in g.members
                ],
            )
            for g in page
        ],
        total_groups=len(chosen),
        total_extra_copies=sum(len(g.members) + g.truncated - 1 for g in scan.groups),
        by_strength=counts,
        reviewed_groups=scan.dismissed_groups,
        sound_index_ready=scan.sound_index_ready,
    )


@router.post("/keep-both", dependencies=[Depends(verify_session)], response_model=KeepBothResponse)
async def keep_both(
    body: KeepBothRequest,
    service: Annotated[DuplicatesFacade, Depends(get_duplicates_service)],
) -> KeepBothResponse:
    """The listed songs were reviewed and all stay: the group is not suggested again."""
    try:
        pairs = await asyncio.to_thread(service.keep_both, body.song_ids)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    return KeepBothResponse(pairs=pairs)


@router.post("/show-again", dependencies=[Depends(verify_session)], response_model=KeepBothResponse)
async def show_again(
    body: KeepBothRequest,
    service: Annotated[DuplicatesFacade, Depends(get_duplicates_service)],
) -> KeepBothResponse:
    """Undo "keep both" for these songs."""
    try:
        pairs = await asyncio.to_thread(service.show_again, body.song_ids)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    return KeepBothResponse(pairs=pairs)


@router.post("/remove", dependencies=[Depends(verify_session)], response_model=RemoveResponse)
async def remove_duplicates(
    body: RemoveRequest,
    service: Annotated[DuplicatesFacade, Depends(get_duplicates_service)],
) -> RemoveResponse:
    """Delete the other copies' files and records, keeping the named song. This cannot be undone."""
    try:
        result = await asyncio.to_thread(service.remove, body.keep_song_id, body.remove_song_ids)
    except LibraryOperationConflict:
        raise HTTPException(
            status_code=409, detail="This library is busy: a scan or tag write is running. Try again once it's done."
        ) from None
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    return RemoveResponse(
        removed=result.removed, failed=[RemoveFailureResponse(path=p, reason=r) for p, r in result.failed]
    )
