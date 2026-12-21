"""Research: actions over every research experiment at once."""

from __future__ import annotations

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends

from nomarr.facades.research_compare import CompareFacade
from nomarr.facades.research_duels import DuelFacade
from nomarr.facades.research_moods import MoodDuelFacade
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web.dependencies import get_compare_service, get_duel_service, get_mood_duel_service

router = APIRouter(prefix="/research", tags=["Research"])

Compare = Annotated[CompareFacade, Depends(get_compare_service)]
Duels = Annotated[DuelFacade, Depends(get_duel_service)]
Moods = Annotated[MoodDuelFacade, Depends(get_mood_duel_service)]


@router.post("/clear", status_code=204, dependencies=[Depends(verify_session)])
async def clear_research(compare: Compare, duels: Duels, moods: Moods) -> None:
    """Delete every research experiment, its votes and its history (Compare, Duels and Moods).

    Library data, indexes and Curate's kept results are not touched. Repeating it is harmless.
    """
    for service in (compare, duels, moods):
        await asyncio.to_thread(service.clear)
