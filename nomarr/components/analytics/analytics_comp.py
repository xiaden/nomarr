"""Analytics computation functions - pure data processing for tag statistics.

PURE LEAF-DOMAIN - These functions operate on in-memory data only:
- Take raw data (rows, dicts, lists) as input
- Perform ONLY aggregation and transformation logic
- Return structured results for presentation layers
- Do NOT import nomarr.persistence, nomarr.services, nomarr.workflows, or nomarr.interfaces
- Do NOT access databases or execute SQL

ARCHITECTURE:
- Analytics is a pure computation layer
- Data is provided by persistence layer (nomarr.persistence.analytics_queries)
- Services/workflows orchestrate: fetch data from persistence, pass to analytics
- Interfaces call services, not analytics directly
"""

from __future__ import annotations

import contextlib
import json
import logging
from collections import Counter, defaultdict
from typing import TYPE_CHECKING

import numpy as np

from nomarr.helpers.dto.analytics_dto import (
    ArtistTagProfile,
    ComputeArtistTagProfileParams,
    ComputeTagCoOccurrenceParams,
    ComputeTagCorrelationMatrixParams,
    ComputeTagFrequenciesParams,
    ComputeTagFrequenciesResult,
    MoodDistributionData,
    MoodTierCountItem,
    TagCoOccurrenceData,
    TagCorrelationData,
)

logger = logging.getLogger(__name__)


def _tag_values(tag_value: object) -> list[str]:
    """Values carried by one tag row: a scalar per row, or a legacy JSON array string."""
    if isinstance(tag_value, str) and tag_value.startswith("["):
        try:
            decoded = json.loads(tag_value)
        except json.JSONDecodeError:
            return [tag_value.strip()]
        if isinstance(decoded, list):
            return [str(v).strip() for v in decoded]
    return [str(tag_value).strip()]


def _tier_name(tag_name: str) -> str:
    """``nom:mood-strict`` and ``mood-strict`` both map to ``mood-strict``."""
    return tag_name.rsplit(":", 1)[-1]


if TYPE_CHECKING:
    from collections.abc import Collection, Mapping

    from numpy.typing import NDArray

    from nomarr.helpers.dataclasses.tag_incidence_dataclass import TagIncidence


def compute_tag_frequencies(params: ComputeTagFrequenciesParams) -> ComputeTagFrequenciesResult:
    """Compute frequency counts from raw tag data.

    Input tag rows are already in "key:value" format (e.g., "mood-strict:happy").
    This function just passes them through with minimal processing.

    Args:
        params: Input parameters with namespace prefix, file count, and tag rows

    Returns:
        ComputeTagFrequenciesResult with nom_tags (as key:value), standard_tags, total_files

    """
    logger.info("[analytics] Computing tag frequencies")
    nom_tag_counts = list(params.nom_tag_rows)
    return ComputeTagFrequenciesResult(
        nom_tags=nom_tag_counts,
        standard_tags={
            "artists": list(params.artist_rows),
            "genres": list(params.genre_rows),
            "albums": list(params.album_rows),
        },
        total_files=params.total_files,
    )


def value_grid(
    incidence: TagIncidence, grid: NDArray[np.bool_], names: Collection[str], *, split: bool
) -> tuple[list[str], NDArray[np.bool_]]:
    """Songs x distinct values over the tags named *names*, values in Python string order.

    With *split*, a legacy JSON-array value counts as each of its items.
    """
    links: list[tuple[int, str]] = []
    for column, tag in enumerate(incidence.tags):
        if tag.name in names:
            items = _tag_values(tag.value) if split else [str(tag.value)]
            links.extend((column, item) for item in items)
    values = sorted({item for _, item in links})
    position = {value: k for k, value in enumerate(values)}
    pick = np.zeros((len(incidence.tags), len(values)), dtype=np.int32)
    for column, item in links:
        pick[column, position[item]] = 1
    return values, (grid.astype(np.int32) @ pick) > 0


def compute_tag_correlation_matrix(params: ComputeTagCorrelationMatrixParams) -> TagCorrelationData:
    """Compute VALUE-based correlation matrix from which songs carry which tags.

    Args:
        params: The incidence of mood and tier tags, which names are moods, the tier tag names, and top_n

    Returns:
        TagCorrelationData with mood-to-mood and mood-to-tier correlations

    """
    logger.info("[analytics] Computing VALUE-based correlation matrix (top %d moods)", params.top_n)
    incidence = params.incidence
    rows_per_tag = np.bincount(incidence.tag_index, minlength=len(incidence.tags))
    mood_counter: Counter = Counter()
    for column, tag in enumerate(incidence.tags):
        if tag.name in params.mood_tag_names and rows_per_tag[column]:
            for mood in _tag_values(tag.value):
                mood_counter[mood] += int(rows_per_tag[column])
    top_moods = [mood for mood, _ in mood_counter.most_common(params.top_n)]
    if not top_moods:
        return TagCorrelationData(mood_correlations={}, mood_tier_correlations={})
    grid = incidence.matrix()
    values, moods = value_grid(incidence, grid, params.mood_tag_names, split=True)
    index = {value: k for k, value in enumerate(values)}
    mood_songs = moods.astype(np.int32)
    together = mood_songs.T @ mood_songs  # songs carrying both moods
    with_tag = mood_songs.T @ grid.astype(np.int32)  # songs carrying the mood and each tag
    mood_correlations: dict[str, dict[str, float]] = {}
    for mood_a in top_moods:
        a = index[mood_a]
        size_a = int(together[a, a])
        if not size_a:
            continue
        correlations: dict[str, float] = {}
        for mood_b in top_moods:
            if mood_a == mood_b:
                continue
            correlations[mood_b] = round(int(together[a, index[mood_b]]) / size_a, 3)
        top_correlations = sorted(correlations.items(), key=lambda x: x[1], reverse=True)[:10]
        mood_correlations[mood_a] = dict(top_correlations)
    mood_tier_correlations: dict[str, dict[str, float]] = {}
    for mood in top_moods:
        a = index[mood]
        size = int(together[a, a])
        if not size:
            continue
        tier_correlations: dict[str, float] = {}
        for tier_tag_key in params.tier_tag_keys:
            tier_name = tier_tag_key.replace(f"{params.namespace}:", "").replace("_tier", "").split("_")[-1]
            tier_value_counts: Counter[str] = Counter()
            for column, tag in enumerate(incidence.tags):
                if tag.name == tier_tag_key and with_tag[a, column]:
                    tier_value_counts[str(tag.value)] += int(with_tag[a, column])
            for tier_value, count in tier_value_counts.items():
                correlation_key = f"{tier_value}_{tier_name}"
                tier_correlations[correlation_key] = round(count / size, 3)
        top_tiers = sorted(tier_correlations.items(), key=lambda x: x[1], reverse=True)[:10]
        mood_tier_correlations[mood] = dict(top_tiers)
    return TagCorrelationData(mood_correlations=mood_correlations, mood_tier_correlations=mood_tier_correlations)


def compute_mood_distribution(mood_counts: Mapping[tuple[str, str], int]) -> MoodDistributionData:
    """Compute mood distribution from how many songs carry each mood tag value.

    Tag values are single moods (legacy JSON-array strings are also accepted).

    Args:
        mood_counts: ``{(mood_type, tag_value): songs}``, e.g. ``("nom:mood-strict", "Happy")``

    Returns:
        MoodDistributionData with mood tier distributions and top moods

    """
    logger.info("[analytics] Computing mood distribution")
    mood_strict_counts: Counter = Counter()
    mood_regular_counts: Counter = Counter()
    mood_loose_counts: Counter = Counter()
    counter_map = {
        "mood-strict": mood_strict_counts,
        "mood-regular": mood_regular_counts,
        "mood-loose": mood_loose_counts,
    }
    for (mood_type, tag_value), count in mood_counts.items():
        counter = counter_map.get(_tier_name(mood_type))
        if counter is None:
            continue
        for mood in _tag_values(tag_value):
            counter[mood] += count
    all_moods: Counter = Counter()
    all_moods.update(mood_strict_counts)
    all_moods.update(mood_regular_counts)
    all_moods.update(mood_loose_counts)
    return MoodDistributionData(
        mood_strict=dict(mood_strict_counts.most_common(20)),
        mood_regular=dict(mood_regular_counts.most_common(20)),
        mood_loose=dict(mood_loose_counts.most_common(20)),
        top_moods=all_moods.most_common(30),
    )


def compute_mood_tier_counts(mood_counts: Mapping[tuple[str, str], int]) -> list[MoodTierCountItem]:
    """Count the songs that carry each mood in each tier.

    A song holds one tag per mood and tier, so the stored per-value count is already a song
    count; nothing is summed across tiers (that would count a song once per tier it is in).

    Args:
        mood_counts: ``{(mood_type, tag_value): songs}``, e.g. ``("nom:mood-strict", "Happy")``

    Returns:
        One item per mood, most songs in the loosest tier first, then by name.

    """
    per_mood: dict[str, dict[str, int]] = defaultdict(lambda: {"mood-strict": 0, "mood-regular": 0, "mood-loose": 0})
    for (mood_type, tag_value), count in mood_counts.items():
        tier = _tier_name(mood_type)
        if tier not in ("mood-strict", "mood-regular", "mood-loose"):
            continue
        for mood in _tag_values(tag_value):
            per_mood[mood][tier] += count
    items = [
        MoodTierCountItem(
            mood=mood, strict=tiers["mood-strict"], regular=tiers["mood-regular"], loose=tiers["mood-loose"]
        )
        for mood, tiers in per_mood.items()
    ]
    return sorted(items, key=lambda item: (-item.loose, -item.regular, -item.strict, item.mood))


def compute_artist_tag_profile(params: ComputeArtistTagProfileParams) -> ArtistTagProfile:
    """Compute tag profile for an artist from raw tag data.

    Args:
        params: Parameters containing artist info, namespace, and tag data

    Returns:
        ArtistTagProfile with artist info, top tags, and mood statistics

    """
    logger.info("[analytics] Computing tag profile for artist: %s", params.artist)
    if params.file_count == 0:
        return ArtistTagProfile(artist=params.artist, file_count=0, top_tags=[], moods=[], avg_tags_per_file=0.0)
    tag_counts: Counter = Counter()
    tag_values: dict[str, list[float]] = defaultdict(list)
    mood_counts: Counter = Counter()
    for tag_key, tag_value in params.tag_rows:
        tag_name = tag_key.replace(params.namespace_prefix, "")
        row_values = _tag_values(tag_value)
        if tag_name in ["mood-strict", "mood-regular", "mood-loose"]:
            for mood in row_values:
                mood_counts[mood] += 1
            continue
        tag_counts[tag_name] += 1
        for raw in row_values:
            with contextlib.suppress(ValueError):
                tag_values[tag_name].append(float(raw))
    top_tags = []
    for tag, count in tag_counts.most_common(params.limit):
        numbers = tag_values.get(tag)
        avg_value = sum(numbers) / len(numbers) if numbers else 0.0
        top_tags.append((tag, count, avg_value))
    total_non_mood_tags = sum(
        (count for tag, count in tag_counts.items() if tag not in ["mood-strict", "mood-regular", "mood-loose"])
    )
    return ArtistTagProfile(
        artist=params.artist,
        file_count=params.file_count,
        top_tags=top_tags,
        moods=mood_counts.most_common(15),
        avg_tags_per_file=total_non_mood_tags / params.file_count if params.file_count else 0.0,
    )


def compute_tag_co_occurrence(params: ComputeTagCoOccurrenceParams) -> TagCoOccurrenceData:
    """Compute tag co-occurrence matrix from tag file sets.

    Builds a matrix where matrix[j][i] = count of files having both x_tags[i] and y_tags[j].

    Args:
        params: Parameters containing X/Y tag specs and file ID mappings

    Returns:
        TagCoOccurrenceData with X/Y tags and co-occurrence matrix

    """
    logger.info("[analytics] Computing tag co-occurrence matrix: %dx%d", len(params.x_tags), len(params.y_tags))
    matrix: list[list[int]] = []
    for y_tag in params.y_tags:
        row: list[int] = []
        y_key = (y_tag.key, y_tag.value)
        y_files = params.tag_data.get(y_key, set())
        for x_tag in params.x_tags:
            x_key = (x_tag.key, x_tag.value)
            x_files = params.tag_data.get(x_key, set())
            intersection_count = len(y_files & x_files)
            row.append(intersection_count)
        matrix.append(row)
    return TagCoOccurrenceData(x_tags=params.x_tags, y_tags=params.y_tags, matrix=matrix)
