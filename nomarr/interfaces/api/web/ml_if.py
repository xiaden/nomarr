"""ML management endpoints for web UI."""

import asyncio
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from nomarr.facades.library import LibraryFacade
from nomarr.facades.ml import MLFacade
from nomarr.facades.tagging import TaggingFacade
from nomarr.helpers.logging_helper import sanitize_exception_message
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.id_codec import resolve_optional_library
from nomarr.interfaces.api.types.info_types import WorkStatusResponse
from nomarr.interfaces.api.types.ml_types import (
    MarkConfiguredRequest,
    MlModelOutputResponse,
    MlModelResponse,
    SectionThresholdRequest,
    SectionThresholdsResponse,
    UpdateOutputLabelRequest,
)
from nomarr.interfaces.api.web.dependencies import get_library_service, get_ml_service, get_tagging_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/machine-learning", tags=["Machine Learning"])


class RecentFileItem(BaseModel):
    """A recently processed file."""

    file_id: str
    path: str
    title: str | None
    artist: str | None
    album: str | None
    activity_at: int
    activity_event: str


class RecentFilesResponse(BaseModel):
    """Response for recently processed files."""

    files: list[RecentFileItem]


@router.get("/section-thresholds", dependencies=[Depends(verify_session)])
async def ml_list_section_thresholds(
    ml_service: Annotated[MLFacade, Depends(get_ml_service)],
) -> SectionThresholdsResponse:
    """How finely each backbone's embeddings are cut into sections (measured defaults, editable)."""
    return SectionThresholdsResponse.model_validate(await asyncio.to_thread(ml_service.list_section_thresholds))


async def _set_section_threshold(ml_service: MLFacade, backbone: str, value: float | None) -> SectionThresholdsResponse:
    try:
        await asyncio.to_thread(ml_service.set_section_threshold, backbone, value)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    return await ml_list_section_thresholds(ml_service)


@router.put("/section-thresholds/{backbone}", dependencies=[Depends(verify_session)])
async def ml_set_section_threshold(
    backbone: str,
    body: SectionThresholdRequest,
    ml_service: Annotated[MLFacade, Depends(get_ml_service)],
) -> SectionThresholdsResponse:
    """Give one backbone its own section threshold."""
    return await _set_section_threshold(ml_service, backbone, body.threshold)


@router.delete("/section-thresholds/{backbone}", dependencies=[Depends(verify_session)])
async def ml_reset_section_threshold(
    backbone: str,
    ml_service: Annotated[MLFacade, Depends(get_ml_service)],
) -> SectionThresholdsResponse:
    """Return one backbone to its measured default section threshold."""
    return await _set_section_threshold(ml_service, backbone, None)


@router.get("/model", dependencies=[Depends(verify_session)])
async def ml_list_models(
    ml_service: Annotated[MLFacade, Depends(get_ml_service)],
) -> list[MlModelResponse]:
    """Return all registered ML model vertices with their configuration status."""
    try:
        docs = await asyncio.to_thread(ml_service.list_all_models)
        return [MlModelResponse.from_model(doc) for doc in docs]
    except Exception as e:
        logger.exception("[ml_if] Failed to list models")
        raise HTTPException(
            status_code=500,
            detail=sanitize_exception_message(e, "Failed to list models"),
        ) from e


@router.get("/model/{model_id}/output", dependencies=[Depends(verify_session)])
async def ml_get_model_outputs(
    model_id: str,
    ml_service: Annotated[MLFacade, Depends(get_ml_service)],
) -> list[MlModelOutputResponse]:
    """Return all output activation vertices for a model."""
    try:
        outputs = await asyncio.to_thread(ml_service.get_model_outputs, model_id)
        return [MlModelOutputResponse.from_domain(output) for output in outputs]
    except Exception as e:
        logger.exception("[ml_if] Failed to get model outputs for %s", model_id)
        raise HTTPException(
            status_code=500,
            detail=sanitize_exception_message(e, "Failed to get model outputs"),
        ) from e


class UpdateOutputLabelResponse(BaseModel):
    """Response for updating a model output label."""

    status: str


@router.patch("/model/{model_id}/output/{output_id}", dependencies=[Depends(verify_session)])
async def ml_update_output_label(
    model_id: str,
    output_id: str,
    body: UpdateOutputLabelRequest,
    ml_service: Annotated[MLFacade, Depends(get_ml_service)],
) -> UpdateOutputLabelResponse:
    """Assign a human-readable label to a model output activation."""
    try:
        await asyncio.to_thread(
            ml_service.update_output_label,
            model_id=model_id,
            output_id=output_id,
            label=body.label,
        )
        return UpdateOutputLabelResponse(status="updated")
    except Exception as e:
        logger.exception("[ml_if] Failed to update output label for %s", output_id)
        raise HTTPException(
            status_code=500,
            detail=sanitize_exception_message(e, "Failed to update output label"),
        ) from e


class MarkConfiguredResponse(BaseModel):
    """Response for marking a model as configured."""

    status: str
    fully_configured: str


@router.post("/model/{model_id}/mark-configured", dependencies=[Depends(verify_session)])
async def ml_mark_model_configured(
    model_id: str,
    body: MarkConfiguredRequest,
    ml_service: Annotated[MLFacade, Depends(get_ml_service)],
) -> MarkConfiguredResponse:
    """Set the fully_configured flag on a model, enabling or disabling it for inference."""
    try:
        await asyncio.to_thread(ml_service.mark_model_configured, model_id=model_id, value=body.value)
        return MarkConfiguredResponse(status="updated", fully_configured=str(body.value).lower())
    except Exception as e:
        logger.exception("[ml_if] Failed to mark model configured for %s", model_id)
        raise HTTPException(
            status_code=500,
            detail=sanitize_exception_message(e, "Failed to update model configuration"),
        ) from e


class VramProbeResponse(BaseModel):
    """Response for scheduling a VRAM probe."""

    status: str


@router.post("/vram-probe", dependencies=[Depends(verify_session)])
async def ml_trigger_vram_probe(
    ml_service: Annotated[MLFacade, Depends(get_ml_service)],
) -> VramProbeResponse:
    """Clear per-model VRAM measurements so the next worker startup re-probes.

    The probe runs automatically on the next discovery worker GPU warmup cycle.
    This endpoint only schedules the re-probe by clearing the existing measurements.
    """
    try:
        await asyncio.to_thread(ml_service.clear_vram_measurements)
        return VramProbeResponse(status="probe_scheduled")
    except Exception as e:
        logger.exception("[ml_if] Failed to clear VRAM measurements")
        raise HTTPException(
            status_code=500,
            detail=sanitize_exception_message(e, "Failed to schedule VRAM probe"),
        ) from e


@router.get("/work-status", dependencies=[Depends(verify_session)])
async def web_work_status(
    library_service: Annotated[LibraryFacade, Depends(get_library_service)],
    tagging_service: Annotated[TaggingFacade, Depends(get_tagging_service)],
) -> WorkStatusResponse:
    """Get unified work status for the system.

    The response includes scanning and ML-processing totals plus a
    ``pipeline_libraries`` projection for each library. Each projection
    exposes scan, hydration, and tag-write state together with recovery
    metadata: ``requested_mode``, ``selected_run_counts`` for the selected
    write run (not global pending work), ``outcome``, ``evidence_class``,
    ``resumable``, ``recovery_action``, and the machine-readable
    ``message_code``. These fields allow clients to distinguish active,
    completed, partial, cancelled, failed, or otherwise recoverable write
    outcomes without inferring them from the compatibility state fields.

    This endpoint is designed for frontend polling to show activity and
    recovery status. Poll at 1s intervals when busy, 30s when idle.
    """
    try:
        result = await asyncio.to_thread(library_service.get_work_status, tagging_service=tagging_service)
        return WorkStatusResponse.from_dto(result)
    except Exception as e:
        logger.exception("[ml_if] Failed to get work status")
        raise HTTPException(
            status_code=500,
            detail=sanitize_exception_message(e, "Failed to get work status"),
        ) from e


@router.get("/recent-activity", dependencies=[Depends(verify_session)])
async def web_recent_activity(
    library_service: Annotated[LibraryFacade, Depends(get_library_service)],
    limit: int = Query(default=20, ge=1, le=100, description="Number of recent files to return"),
    library_id: str | None = Query(default=None, description="Optional library ID to filter by"),
) -> RecentFilesResponse:
    """Get recently processed files.

    Returns files sorted by scanned_at descending.
    """
    library = await resolve_optional_library(library_service, library_id)
    try:
        files = await asyncio.to_thread(library_service.get_recently_processed, limit=limit, library=library)
        return RecentFilesResponse(files=[RecentFileItem(**file_doc) for file_doc in files])
    except Exception as e:
        logger.exception("[ml_if] Failed to get recent activity")
        raise HTTPException(
            status_code=500,
            detail=sanitize_exception_message(e, "Failed to get recent activity"),
        ) from e
