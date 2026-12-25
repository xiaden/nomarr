"""Calibration management endpoints for web UI."""

from __future__ import annotations

import asyncio
import logging
from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, HTTPException

from nomarr.facades.calibration import (
    CalibrationFacade,  # FastAPI resolves Annotated[...] at route registration
)
from nomarr.facades.tagging import (
    TaggingFacade,  # FastAPI resolves Annotated[...] at route registration
)
from nomarr.helpers.dataclasses.head_thresholds_dataclass import DEFAULT_HEAD_THRESHOLDS
from nomarr.helpers.logging_helper import sanitize_exception_message
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.types.calibration_types import (
    ApplyCalibrationResultResponse,
    ApplyCalibrationStatusResponse,
    BackgroundStartResponse,
    HeadThresholdsItem,
    HeadThresholdsListResponse,
    HeadThresholdsUpdateResponse,
    HeadThresholdValues,
    MoodChange,
    ShippedCalibrationResponse,
)
from nomarr.interfaces.api.web.dependencies import get_calibration_service, get_tagging_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/calibration", tags=["Calibration"])


@router.get("", response_model=ShippedCalibrationResponse, dependencies=[Depends(verify_session)])
async def get_shipped_calibration(
    calibration_service: Annotated[CalibrationFacade, Depends(get_calibration_service)],
) -> ShippedCalibrationResponse:
    """The calibration this version ships: every label's 5th and 95th percentile and the spread they came from."""
    return ShippedCalibrationResponse(**await asyncio.to_thread(calibration_service.shipped_calibration))


@router.post("/apply/start", response_model=BackgroundStartResponse, dependencies=[Depends(verify_session)])
async def start_apply_calibration(
    tagging_service: Annotated[TaggingFacade, Depends(get_tagging_service)],
) -> BackgroundStartResponse:
    """Give the songs that wait for new moods those moods, in the background."""
    try:
        if tagging_service.is_apply_running():
            return BackgroundStartResponse(status="already_running", message="A mood update is already running")

        tagging_service.start_apply_calibration_background()
        return BackgroundStartResponse(status="started", message="Mood update started")
    except Exception as e:
        logger.error(f"[Web API] Failed to start calibration apply: {e}", exc_info=True)
        raise HTTPException(
            status_code=500, detail=sanitize_exception_message(e, "Failed to start calibration apply")
        ) from e


@router.get("/apply/status", response_model=ApplyCalibrationStatusResponse, dependencies=[Depends(verify_session)])
async def get_apply_calibration_status(
    tagging_service: Annotated[TaggingFacade, Depends(get_tagging_service)],
) -> ApplyCalibrationStatusResponse:
    """Status and progress of the mood update."""
    status = tagging_service.get_apply_combined_status()
    apply_result = status.get("result")
    return ApplyCalibrationStatusResponse(
        status=status["status"],
        result=ApplyCalibrationResultResponse(**apply_result) if apply_result else None,
        error=status.get("error"),
        total_files=status["total_files"],
        completed_files=status["completed_files"],
        current_file=status.get("current_file"),
        is_running=status["is_running"],
        mood_changes=[MoodChange(**change) for change in cast("list[dict[str, Any]]", status.get("mood_changes", []))],
    )


@router.get("/thresholds", response_model=HeadThresholdsListResponse, dependencies=[Depends(verify_session)])
async def list_head_thresholds(
    calibration_service: Annotated[CalibrationFacade, Depends(get_calibration_service)],
) -> HeadThresholdsListResponse:
    """Every classification head with the tier thresholds it uses."""
    heads = await asyncio.to_thread(calibration_service.list_head_thresholds)
    return HeadThresholdsListResponse(
        heads=[HeadThresholdsItem(**head) for head in heads],
        defaults=HeadThresholdValues(**DEFAULT_HEAD_THRESHOLDS.to_dict()),
    )


async def _set_thresholds(
    calibration_service: CalibrationFacade, head_name: str, values: dict[str, Any] | None
) -> HeadThresholdsUpdateResponse:
    try:
        started = await asyncio.to_thread(calibration_service.set_head_thresholds, head_name, values)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e)) from None
    return HeadThresholdsUpdateResponse(reapply_started=started)


@router.put(
    "/thresholds/{head_name}", response_model=HeadThresholdsUpdateResponse, dependencies=[Depends(verify_session)]
)
async def set_head_thresholds(
    head_name: str,
    values: HeadThresholdValues,
    calibration_service: Annotated[CalibrationFacade, Depends(get_calibration_service)],
) -> HeadThresholdsUpdateResponse:
    """Give one head its own thresholds, then decide every song's moods again from its stored scores."""
    return await _set_thresholds(calibration_service, head_name, values.model_dump())


@router.delete(
    "/thresholds/{head_name}", response_model=HeadThresholdsUpdateResponse, dependencies=[Depends(verify_session)]
)
async def reset_head_thresholds(
    head_name: str,
    calibration_service: Annotated[CalibrationFacade, Depends(get_calibration_service)],
) -> HeadThresholdsUpdateResponse:
    """Return one head to the default thresholds, then decide every song's moods again."""
    return await _set_thresholds(calibration_service, head_name, None)
