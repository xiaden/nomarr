"""Configuration management endpoints for web UI."""

import asyncio
import logging
from typing import TYPE_CHECKING, Annotated

from fastapi import APIRouter, Depends, HTTPException

from nomarr.helpers.config_schema import WEB_EDITABLE_KEYS
from nomarr.helpers.constants.format_conversion import REACQUIRE_POLICY_KEYS
from nomarr.helpers.logging_helper import sanitize_exception_message
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.types.config_types import ConfigResponse, ConfigUpdateRequest, ConfigUpdateResponse
from nomarr.interfaces.api.web.dependencies import get_config_service, get_format_conversion_service

logger = logging.getLogger(__name__)
if TYPE_CHECKING:
    from nomarr.services.config_svc import ConfigService
router = APIRouter(prefix="/config", tags=["Config"])


@router.get("")
def get_config(
    _session: Annotated[dict, Depends(verify_session)],
    config_service: Annotated[ConfigService, Depends(get_config_service)],
) -> ConfigResponse:
    """Get current configuration values (Web UI editable subset only)."""
    try:
        result = config_service.get_config_for_web(worker_service=None)
        return ConfigResponse.from_dto(result)
    except Exception as e:
        logger.exception("[Web API] Error getting config")
        raise HTTPException(status_code=500, detail=sanitize_exception_message(e, "Failed to get configuration")) from e


@router.post("")
async def update_config(
    request: ConfigUpdateRequest,
    _session: Annotated[dict, Depends(verify_session)],
    config_service: Annotated[ConfigService, Depends(get_config_service)],
) -> ConfigUpdateResponse:
    """Update a web-editable configuration value (non-infrastructure keys only)."""
    try:
        key = request.key
        value = request.value
        if key not in WEB_EDITABLE_KEYS:
            raise HTTPException(
                status_code=400,
                detail=f"Config key '{key}' cannot be edited via Web UI (set via config file or environment)",
            )
        if key in REACQUIRE_POLICY_KEYS:
            # The list follows the bars at once: every song's flag is recomputed before the request ends.
            formats = get_format_conversion_service()
            formats.check_rule(key, value)
            await asyncio.to_thread(config_service.set, key, value)
            await asyncio.to_thread(formats.refresh_reacquire)
        else:
            await asyncio.to_thread(config_service.set, key, value)
        return ConfigUpdateResponse(status="success", message=f"Config '{key}' updated successfully.")
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.exception("[Web API] Error updating config")
        raise HTTPException(
            status_code=500, detail=sanitize_exception_message(e, "Failed to update configuration")
        ) from e
