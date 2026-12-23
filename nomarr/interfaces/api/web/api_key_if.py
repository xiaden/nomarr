"""API key management endpoints.

Makes the Nomarr API key used by external integrations (shown once), and manages Navidrome
plugin enrolment (one-time codes, enrolled clients).
Auth: session token (verify_session).
"""

from __future__ import annotations

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from nomarr.facades.keys import (
    KeyFacade,  # FastAPI resolves Annotated[...] at route registration
)
from nomarr.interfaces.api.auth import get_key_service, verify_session
from nomarr.interfaces.api.types.api_key_types import (
    ApiKeyResponse,
    ApiKeyStatusResponse,
    NavidromeClientResponse,
    NavidromeEnrolmentCodeResponse,
)

router = APIRouter(prefix="/api-key", tags=["API Key"], dependencies=[Depends(verify_session)])


@router.get("", response_model=ApiKeyStatusResponse)
async def get_api_key_status(
    key_service: Annotated[KeyFacade, Depends(get_key_service)],
) -> ApiKeyStatusResponse:
    """Say whether an API key exists. Only its digest is stored, so it cannot be shown again."""
    return ApiKeyStatusResponse(is_set=await asyncio.to_thread(key_service.has_api_key))


@router.post("/regenerate", response_model=ApiKeyResponse)
async def regenerate_api_key(
    key_service: Annotated[KeyFacade, Depends(get_key_service)],
) -> ApiKeyResponse:
    """Make a new API key and return it: the only time it is sent."""
    key = await asyncio.to_thread(key_service.regenerate_api_key)
    return ApiKeyResponse(api_key=key)


@router.post("/navidrome-enrolment-code", response_model=NavidromeEnrolmentCodeResponse)
async def create_navidrome_enrolment_code(
    key_service: Annotated[KeyFacade, Depends(get_key_service)],
) -> NavidromeEnrolmentCodeResponse:
    """Create a one-time code (15 minutes) that a Navidrome plugin trades for its own credential."""
    code, expires_at = await asyncio.to_thread(key_service.create_navidrome_enrolment_code)
    return NavidromeEnrolmentCodeResponse(code=code, expires_at=expires_at)


@router.get("/navidrome-clients", response_model=list[NavidromeClientResponse])
async def list_navidrome_clients(
    key_service: Annotated[KeyFacade, Depends(get_key_service)],
) -> list[NavidromeClientResponse]:
    """List enrolled Navidrome plugin clients."""
    clients = await asyncio.to_thread(key_service.list_navidrome_clients)
    return [NavidromeClientResponse(client_id=c.client_id, name=c.name, created_at=c.created_at) for c in clients]


@router.delete("/navidrome-clients/{client_id}", status_code=204)
async def revoke_navidrome_client(
    client_id: str,
    key_service: Annotated[KeyFacade, Depends(get_key_service)],
) -> None:
    """Revoke an enrolled Navidrome plugin client."""
    if not await asyncio.to_thread(key_service.revoke_navidrome_client, client_id):
        raise HTTPException(status_code=404, detail="Unknown client")
