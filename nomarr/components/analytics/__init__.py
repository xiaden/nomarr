"""Analytics package."""

# Re-export DTOs from helpers/dto for backward compatibility
from nomarr.helpers.dto.analytics_dto import (
    MoodDistributionData,
    TagCoOccurrenceData,
    TagCorrelationData,
)

from .analytics_comp import (
    compute_mood_distribution,
    compute_mood_tier_counts,
    compute_tag_co_occurrence,
    compute_tag_correlation_matrix,
    compute_tag_frequencies,
)

__all__ = [
    "MoodDistributionData",
    "TagCoOccurrenceData",
    "TagCorrelationData",
    "compute_mood_distribution",
    "compute_mood_tier_counts",
    "compute_tag_co_occurrence",
    "compute_tag_correlation_matrix",
    "compute_tag_frequencies",
]
