"""Web UI preferences for the single account."""

import asyncio
from dataclasses import asdict
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from nomarr.facades.preferences import PreferencesFacade
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web.dependencies import get_preferences_facade

router = APIRouter(prefix="/preferences", tags=["Preferences"])


class UiPreferencesModel(BaseModel):
    """Simple/Expert mode, intros already seen, layers left open."""

    mode: Literal["simple", "expert"]
    seen_intros: list[str]
    open_layers: list[str]


class UiPreferencesUpdate(BaseModel):
    """Partial update; omitted fields keep their value."""

    mode: Literal["simple", "expert"] | None = None
    seen_intros: list[str] | None = None
    open_layers: list[str] | None = None


@router.get("", dependencies=[Depends(verify_session)])
async def get_preferences(
    preferences: Annotated[PreferencesFacade, Depends(get_preferences_facade)],
) -> UiPreferencesModel:
    return UiPreferencesModel(**asdict(await asyncio.to_thread(preferences.get)))


@router.patch("", dependencies=[Depends(verify_session)])
async def update_preferences(
    changes: UiPreferencesUpdate,
    preferences: Annotated[PreferencesFacade, Depends(get_preferences_facade)],
) -> UiPreferencesModel:
    try:
        updated = await asyncio.to_thread(preferences.update, changes.model_dump(exclude_none=True))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return UiPreferencesModel(**asdict(updated))
