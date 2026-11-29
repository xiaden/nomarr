"""Research -> Moods: blind duels on mood read by section vs over the whole song."""

from __future__ import annotations

import asyncio
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from nomarr.facades.research_moods import MoodDuelFacade
from nomarr.facades.research_rankings import ResearchUnavailableError
from nomarr.helpers.song_locator_codec import encode_song_locator
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.types.research_types import (
    CompareSong,
    DuelSettings,
    IndexBuildStarted,
    MoodDuel,
    MoodState,
    MoodVote,
)
from nomarr.interfaces.api.web.dependencies import get_mood_duel_service

router = APIRouter(prefix="/research/moods", tags=["Research"])

Moods = Annotated[MoodDuelFacade, Depends(get_mood_duel_service)]


def _song(card: dict[str, Any]) -> CompareSong:
    return CompareSong(
        file_id=encode_song_locator(card["song"]), title=card["title"], artist=card["artist"], album=card["album"]
    )


async def _state(service: MoodDuelFacade) -> MoodState:
    state, index = await asyncio.gather(asyncio.to_thread(service.state), asyncio.to_thread(service.index_status))
    return MoodState.model_validate({**state, "index": index})


@router.get("", dependencies=[Depends(verify_session)])
async def mood_state(service: Moods) -> MoodState:
    """Experiment settings and progress, mood index readiness, and the result once it may be shown."""
    return await _state(service)


@router.post("/index", dependencies=[Depends(verify_session)])
async def build_mood_index(service: Moods) -> IndexBuildStarted:
    """Build the mood index from stored head streams (background; section indexes untouched)."""
    return IndexBuildStarted(started=await asyncio.to_thread(service.start_index_build))


@router.post("/experiment", dependencies=[Depends(verify_session)])
async def new_experiment(settings: DuelSettings, service: Moods) -> MoodState:
    """End the current experiment (its result is kept in history) and start a new one."""
    try:
        await asyncio.to_thread(service.new_experiment, settings.model_dump())
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    return await _state(service)


@router.post("/reveal", dependencies=[Depends(verify_session)])
async def reveal(service: Moods) -> MoodState:
    """Show the result now. Ends the experiment: no more votes."""
    await asyncio.to_thread(service.reveal)
    return await _state(service)


@router.get("/duel", dependencies=[Depends(verify_session)])
async def next_duel(service: Moods) -> MoodDuel:
    """The open duel, or a new one."""
    try:
        duel = await asyncio.to_thread(service.next_duel)
    except ResearchUnavailableError as e:
        raise HTTPException(status_code=409, detail=str(e)) from None
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e)) from None
    return MoodDuel(
        id=duel["id"],
        kind=duel["kind"],
        mood=duel["mood"],
        seed=_song(duel["seed"]) if duel["seed"] else None,
        a=_song(duel["a"]),
        b=_song(duel["b"]),
    )


@router.post("/duel/{duel_id}/vote", dependencies=[Depends(verify_session)])
async def vote(duel_id: str, body: MoodVote, service: Moods) -> MoodState:
    """Answer the duel (a, b, both or neither), or skip it."""
    try:
        await asyncio.to_thread(service.vote, duel_id, body.answer, skip=body.skip)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e)) from None
    return await _state(service)
