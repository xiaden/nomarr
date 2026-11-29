"""Research -> Duels: blind head-to-head, one disagreement between the methods at a time."""

from __future__ import annotations

import asyncio
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from nomarr.facades.research_duels import DuelFacade
from nomarr.facades.research_rankings import ResearchUnavailableError
from nomarr.helpers.song_locator_codec import encode_song_locator
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.types.research_types import CompareSong, Duel, DuelSettings, DuelState, DuelVote
from nomarr.interfaces.api.web.dependencies import get_duel_service

router = APIRouter(prefix="/research/duels", tags=["Research"])

Duels = Annotated[DuelFacade, Depends(get_duel_service)]


def _song(card: dict[str, Any]) -> CompareSong:
    return CompareSong(
        file_id=encode_song_locator(card["song"]), title=card["title"], artist=card["artist"], album=card["album"]
    )


async def _state(service: DuelFacade) -> DuelState:
    return DuelState.model_validate(await asyncio.to_thread(service.state))


@router.get("", dependencies=[Depends(verify_session)])
async def duel_state(service: Duels) -> DuelState:
    """Experiment settings and progress, and the result once it may be shown."""
    return await _state(service)


@router.post("/experiment", dependencies=[Depends(verify_session)])
async def new_experiment(settings: DuelSettings, service: Duels) -> DuelState:
    """End the current experiment (its result is kept in history) and start a new one."""
    try:
        await asyncio.to_thread(service.new_experiment, settings.model_dump())
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    return await _state(service)


@router.post("/reveal", dependencies=[Depends(verify_session)])
async def reveal(service: Duels) -> DuelState:
    """Show the result now. Ends the experiment: no more votes."""
    await asyncio.to_thread(service.reveal)
    return await _state(service)


@router.get("/duel", dependencies=[Depends(verify_session)])
async def next_duel(service: Duels) -> Duel:
    """The open duel, or a new one."""
    try:
        duel = await asyncio.to_thread(service.next_duel)
    except ResearchUnavailableError as e:
        raise HTTPException(status_code=409, detail=str(e)) from None
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e)) from None
    return Duel(id=duel["id"], seed=_song(duel["seed"]), a=_song(duel["a"]), b=_song(duel["b"]))


@router.post("/duel/{duel_id}/vote", dependencies=[Depends(verify_session)])
async def vote(duel_id: str, body: DuelVote, service: Duels) -> DuelState:
    """Answer both questions (closer, rather hear next: a, b, both or neither), or skip the duel."""
    try:
        await asyncio.to_thread(service.vote, duel_id, body.closer, body.next, skip=body.skip)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e)) from None
    return await _state(service)
