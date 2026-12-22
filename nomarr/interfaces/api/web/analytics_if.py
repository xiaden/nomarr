"""Analytics endpoints for web UI."""

import asyncio
import logging
from typing import TYPE_CHECKING, Annotated

from fastapi import APIRouter, Depends, HTTPException

from nomarr.helpers.logging_helper import sanitize_exception_message
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.id_codec import resolve_optional_library
from nomarr.interfaces.api.types.analytics_types import (
    CollectionOverviewResponse,
    MoodAnalysisResponse,
    MoodDistributionResponse,
    MoodTierCountsResponse,
    TagCoOccurrenceRequest,
    TagCoOccurrencesResponse,
    TagCorrelationsResponse,
    TagFrequenciesResponse,
)
from nomarr.interfaces.api.web.dependencies import get_analytics_service, get_library_service

logger = logging.getLogger(__name__)
if TYPE_CHECKING:
    from nomarr.facades.analytics import AnalyticsFacade
    from nomarr.facades.library import LibraryFacade
router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/tag-frequencies", dependencies=[Depends(verify_session)])
async def web_analytics_tag_frequencies(
    limit: int = 50,
    analytics_service: "AnalyticsFacade" = Depends(get_analytics_service),
) -> TagFrequenciesResponse:
    """Get tag frequency statistics."""
    try:
        result = await asyncio.to_thread(analytics_service.get_tag_frequencies_with_result, limit=limit)
        return TagFrequenciesResponse.from_dto(result)
    except Exception as e:
        logger.exception("[Web API] Error getting tag frequencies")
        raise HTTPException(
            status_code=500,
            detail=sanitize_exception_message(e, "Failed to get tag frequencies"),
        ) from e


@router.get("/mood-distribution", dependencies=[Depends(verify_session)])
async def web_analytics_mood_distribution(
    analytics_service: Annotated["AnalyticsFacade", Depends(get_analytics_service)],
    library_service: Annotated["LibraryFacade", Depends(get_library_service)],
    library_id: str | None = None,
) -> MoodDistributionResponse:
    """Get mood tag distribution.

    Optionally filtered by library name.
    """
    library = await resolve_optional_library(library_service, library_id)
    try:
        result = await asyncio.to_thread(analytics_service.get_mood_distribution_with_result, library=library)
        return MoodDistributionResponse.from_dto(result)
    except Exception as e:
        logger.exception("[Web API] Error getting mood distribution")
        raise HTTPException(
            status_code=500,
            detail=sanitize_exception_message(e, "Failed to get mood distribution"),
        ) from e


@router.get("/mood-tier-counts", dependencies=[Depends(verify_session)])
async def web_analytics_mood_tier_counts(
    analytics_service: Annotated["AnalyticsFacade", Depends(get_analytics_service)],
    library_service: Annotated["LibraryFacade", Depends(get_library_service)],
    library_id: str | None = None,
) -> MoodTierCountsResponse:
    """Get how many songs carry each mood in each tier (strict, regular, loose).

    Optionally filtered by library.
    """
    library = await resolve_optional_library(library_service, library_id)
    try:
        result = await asyncio.to_thread(analytics_service.get_mood_tier_counts_with_result, library=library)
        return MoodTierCountsResponse.from_dto(result)
    except Exception as e:
        logger.exception("[Web API] Error getting mood tier counts")
        raise HTTPException(
            status_code=500,
            detail=sanitize_exception_message(e, "Failed to get mood tier counts"),
        ) from e


@router.get("/tag-correlations", dependencies=[Depends(verify_session)])
async def web_analytics_tag_correlations(
    top_n: int = 20,
    analytics_service: "AnalyticsFacade" = Depends(get_analytics_service),
) -> TagCorrelationsResponse:
    """Get VALUE-based correlation matrix for mood values, genres, and attributes.

    Returns mood-to-mood, mood-to-genre, and mood-to-tier correlations.
    """
    try:
        result_dto = await asyncio.to_thread(analytics_service.get_tag_correlation_matrix, top_n=top_n)
        return TagCorrelationsResponse.from_dto(result_dto)
    except Exception as e:
        logger.exception("[Web API] Error getting tag correlations")
        raise HTTPException(
            status_code=500,
            detail=sanitize_exception_message(e, "Failed to get tag correlations"),
        ) from e


@router.post("/tag-co-occurrences", dependencies=[Depends(verify_session)])
async def web_analytics_tag_co_occurrences(
    request: TagCoOccurrenceRequest,
    analytics_service: Annotated["AnalyticsFacade", Depends(get_analytics_service)],
    library_service: Annotated["LibraryFacade", Depends(get_library_service)],
    library_id: str | None = None,
) -> TagCoOccurrencesResponse:
    """Get tag co-occurrence matrix for arbitrary tag sets.

    Computes a matrix where matrix[j][i] = count of files having both x[i] and y[j].
    Maximum 16x16 matrix size. Inputs exceeding limits are trimmed with warning.
    Optionally filtered by library name.
    """
    library = await resolve_optional_library(library_service, library_id)
    try:
        x_tags = request.x_axis[:16]
        y_tags = request.y_axis[:16]
        if len(request.x_axis) > 16 or len(request.y_axis) > 16:
            logger.warning(
                f"[Web API] Tag co-occurrence request exceeded 16x16 limit. "
                f"Trimmed from {len(request.x_axis)}x{len(request.y_axis)} to {len(x_tags)}x{len(y_tags)}"
            )
        x_tuples = [(tag.key, tag.value) for tag in x_tags]
        y_tuples = [(tag.key, tag.value) for tag in y_tags]
        result_dto = await asyncio.to_thread(
            analytics_service.get_tag_co_occurrence,
            x_tags=x_tuples,
            y_tags=y_tuples,
            library=library,
        )
        return TagCoOccurrencesResponse.from_dto(result_dto)
    except Exception as e:
        logger.exception("[Web API] Error getting tag co-occurrences")
        raise HTTPException(
            status_code=500,
            detail=sanitize_exception_message(e, "Failed to get tag co-occurrences"),
        ) from e


@router.get("/collection-overview", dependencies=[Depends(verify_session)])
async def web_analytics_collection_overview(
    analytics_service: Annotated["AnalyticsFacade", Depends(get_analytics_service)],
    library_service: Annotated["LibraryFacade", Depends(get_library_service)],
    library_id: str | None = None,
) -> CollectionOverviewResponse:
    """Get collection overview statistics.

    Returns library stats, year/genre distributions.
    Optionally filtered by library name.
    """
    library = await resolve_optional_library(library_service, library_id)
    try:
        result = await asyncio.to_thread(analytics_service.get_collection_overview, library=library)
        return CollectionOverviewResponse.from_dto(result)  # type: ignore[arg-type]
    except Exception as e:
        logger.exception("[Web API] Error getting collection overview")
        raise HTTPException(
            status_code=500,
            detail=sanitize_exception_message(e, "Failed to get collection overview"),
        ) from e


@router.get("/mood-analysis", dependencies=[Depends(verify_session)])
async def web_analytics_mood_analysis(
    analytics_service: Annotated["AnalyticsFacade", Depends(get_analytics_service)],
    library_service: Annotated["LibraryFacade", Depends(get_library_service)],
    library_id: str | None = None,
) -> MoodAnalysisResponse:
    """Get mood analysis statistics.

    Returns mood coverage, balance, and top pairs by tier.
    Optionally filtered by library name.
    """
    library = await resolve_optional_library(library_service, library_id)
    try:
        result = await asyncio.to_thread(analytics_service.get_mood_analysis, library=library)
        return MoodAnalysisResponse.from_dto(result)  # type: ignore[arg-type]
    except Exception as e:
        logger.exception("[Web API] Error getting mood analysis")
        raise HTTPException(
            status_code=500,
            detail=sanitize_exception_message(e, "Failed to get mood analysis"),
        ) from e
