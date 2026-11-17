"""Research -> Compare: blind A/B playlists, with and without section similarity."""

from __future__ import annotations

import asyncio
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from nomarr.facades.research_compare import CompareFacade, CompareUnavailableError
from nomarr.helpers.song_locator_codec import encode_song_locator
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.types.research_types import (
    CompareSettings,
    CompareSong,
    CompareState,
    CompareTrial,
    CompareVote,
    IndexBuildStarted,
)
from nomarr.interfaces.api.web.dependencies import get_compare_service

router = APIRouter(prefix="/research/compare", tags=["Research"])

Compare = Annotated[CompareFacade, Depends(get_compare_service)]


async def _state(service: CompareFacade) -> CompareState:
    state, index = await asyncio.gather(asyncio.to_thread(service.state), asyncio.to_thread(service.index_status))
    return CompareState.model_validate({**state, "index": index})


def _song(card: dict[str, Any]) -> CompareSong:
    return CompareSong(
        file_id=encode_song_locator(card["song"]), title=card["title"], artist=card["artist"], album=card["album"]
    )


@router.get("", dependencies=[Depends(verify_session)])
async def compare_state(service: Compare) -> CompareState:
    """Experiment settings and progress, index readiness, and the result once it may be shown."""
    return await _state(service)


@router.post("/index", dependencies=[Depends(verify_session)])
async def build_section_index(service: Compare) -> IndexBuildStarted:
    """Rebuild every backbone's section index at its current threshold (background)."""
    return IndexBuildStarted(started=await asyncio.to_thread(service.start_index_build))


@router.post("/experiment", dependencies=[Depends(verify_session)])
async def new_experiment(settings: CompareSettings, service: Compare) -> CompareState:
    """End the current experiment (its result is kept in history) and start a new one."""
    try:
        await asyncio.to_thread(service.new_experiment, settings.model_dump())
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    return await _state(service)


@router.post("/reveal", dependencies=[Depends(verify_session)])
async def reveal(service: Compare) -> CompareState:
    """Show the result now. Ends the experiment: no more votes."""
    await asyncio.to_thread(service.reveal)
    return await _state(service)


@router.get("/trial", dependencies=[Depends(verify_session)])
async def next_trial(service: Compare) -> CompareTrial:
    """The open pair of playlists, or a new one."""
    try:
        trial = await asyncio.to_thread(service.next_trial)
    except CompareUnavailableError as e:
        raise HTTPException(status_code=409, detail=str(e)) from None
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e)) from None
    return CompareTrial(
        id=trial["id"],
        seed=_song(trial["seed"]),
        a=[_song(c) for c in trial["a"]],
        b=[_song(c) for c in trial["b"]],
    )


@router.post("/trial/{trial_id}/vote", dependencies=[Depends(verify_session)])
async def vote(trial_id: str, body: CompareVote, service: Compare) -> CompareState:
    """Record which playlist fit the seed better: a, b, same, or skip."""
    try:
        await asyncio.to_thread(service.vote, trial_id, body.choice)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e)) from None
    return await _state(service)
