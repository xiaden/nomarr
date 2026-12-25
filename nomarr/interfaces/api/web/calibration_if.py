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
from nomarr.helpers.logging_helper import sanitize_exception_message
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.types.calibration_types import (
    ApplyCalibrationResultResponse,
    ApplyCalibrationStatusResponse,
    BackgroundStartResponse,
    CutoffsUpdateResponse,
    LabelCutoffsItem,
    LabelCutoffsListResponse,
    MoodChange,
    ShippedCalibrationResponse,
    TierCutoffValues,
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


@router.get("/thresholds", response_model=LabelCutoffsListResponse, dependencies=[Depends(verify_session)])
async def list_cutoffs(
    calibration_service: Annotated[CalibrationFacade, Depends(get_calibration_service)],
) -> LabelCutoffsListResponse:
    """Every output with shipped cut-offs, with the cut-offs it uses."""
    outputs = await asyncio.to_thread(calibration_service.list_cutoffs)
    return LabelCutoffsListResponse(outputs=[LabelCutoffsItem(**output) for output in outputs])


async def _set_cutoffs(
    calibration_service: CalibrationFacade, head_name: str, output_index: int, values: dict[str, Any] | None
) -> CutoffsUpdateResponse:
    try:
        started = await asyncio.to_thread(calibration_service.set_cutoffs, head_name, output_index, values)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e)) from None
    return CutoffsUpdateResponse(reapply_started=started)


@router.put(
    "/thresholds/{head_name}/{output_index}",
    response_model=CutoffsUpdateResponse,
    dependencies=[Depends(verify_session)],
)
async def set_cutoffs(
    head_name: str,
    output_index: int,
    values: TierCutoffValues,
    calibration_service: Annotated[CalibrationFacade, Depends(get_calibration_service)],
) -> CutoffsUpdateResponse:
    """Give one label its own cut-offs, then decide every song's moods again from its stored scores."""
    return await _set_cutoffs(calibration_service, head_name, output_index, values.model_dump())


@router.delete(
    "/thresholds/{head_name}/{output_index}",
    response_model=CutoffsUpdateResponse,
    dependencies=[Depends(verify_session)],
)
async def reset_cutoffs(
    head_name: str,
    output_index: int,
    calibration_service: Annotated[CalibrationFacade, Depends(get_calibration_service)],
) -> CutoffsUpdateResponse:
    """Return one label to its shipped cut-offs, then decide every song's moods again."""
    return await _set_cutoffs(calibration_service, head_name, output_index, None)
