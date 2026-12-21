"""Mood analysis analytics - coverage, balance, top pairs, dominant vibes, distribution, correlations.

Each call reads its tags once as a ``TagIncidence`` (which songs carry which tag
values) and counts with set arithmetic on that grid. The library carries about
half a million mood assignments; reading them as rows, or once per tag value,
took minutes.
"""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING, Any, TypedDict

import numpy as np

from nomarr.components.analytics.analytics_comp import (
    DominantVibeResult,
    compute_dominant_vibes,
    compute_tag_correlation_matrix,
    value_grid,
)
from nomarr.components.library.library_song_query_comp import get_library_stats
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity
from nomarr.helpers.dto.analytics_dto import ComputeTagCorrelationMatrixParams

if TYPE_CHECKING:
    from numpy.typing import NDArray

    from nomarr.helpers.dataclasses.library_dataclass import Library
    from nomarr.helpers.dataclasses.tag_incidence_dataclass import TagIncidence
    from nomarr.helpers.dto.analytics_dto import TagCorrelationData
    from nomarr.persistence.db import Database


_MOOD_TAG_NAMES = ("nom:mood-strict", "nom:mood-regular", "nom:mood-loose")
_TIERS = ("strict", "regular", "loose")
#: Mood names whose values count for each tier's pairs: a looser tier includes the stricter ones.
_TIER_HIERARCHY: dict[str, tuple[str, ...]] = {
    "strict": _MOOD_TAG_NAMES[:1],
    "regular": _MOOD_TAG_NAMES[:2],
    "loose": _MOOD_TAG_NAMES,
}


class MoodAnalysisResult(TypedDict):
    """Result shape for compute_mood_analysis."""

    coverage: dict[str, Any]
    balance: dict[str, Any]
    top_pairs_by_tier: dict[str, Any]
    dominant_vibes: list[DominantVibeResult]


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _scope(library: Library | None) -> LibraryIdentity | None:
    """The library to count within; a library without a UUID scopes nothing."""
    if library is None or not library.library_uuid:
        return None
    return LibraryIdentity(library_uuid=library.library_uuid)


def _mood_incidence(db: Database, library: Library | None) -> TagIncidence:
    return db.library.tag_incidence(_MOOD_TAG_NAMES, library=_scope(library))


def _tag_counts(incidence: TagIncidence) -> NDArray[np.int64]:
    """Songs carrying each tag column."""
    return np.bincount(incidence.tag_index, minlength=len(incidence.tags))


def _coverage(incidence: TagIncidence, grid: NDArray[np.bool_], total_files: int) -> dict[str, Any]:
    if total_files == 0:
        return {
            "total_files": 0,
            "tiers": {t: {"tagged": 0, "percentage": 0.0} for t in _TIERS},
        }
    result: dict[str, Any] = {"total_files": total_files, "tiers": {}}
    for tier in _TIERS:
        name = f"nom:mood-{tier}"
        columns = [j for j, tag in enumerate(incidence.tags) if tag.name == name]
        tagged = int(grid[:, columns].any(axis=1).sum()) if columns else 0
        result["tiers"][tier] = {"tagged": tagged, "percentage": round(tagged / total_files * 100, 1)}
    return result


def _balance(incidence: TagIncidence) -> dict[str, Any]:
    counts = _tag_counts(incidence)
    result: dict[str, Any] = {}
    for tier in _TIERS:
        name = f"nom:mood-{tier}"
        counter: Counter[str] = Counter()
        for column, tag in enumerate(incidence.tags):
            if tag.name != name or not counts[column]:
                continue
            tag_value = str(tag.value)
            # Split compound moods like "(happy,sad)"
            if tag_value.startswith("(") and tag_value.endswith(")"):
                for mood in tag_value[1:-1].split(","):
                    mood = mood.strip()
                    if mood:
                        counter[mood] += int(counts[column])
            else:
                counter[tag_value] += int(counts[column])
        result[tier] = [
            {"mood": mood, "count": count} for mood, count in sorted(counter.items(), key=lambda x: (-x[1], x[0]))
        ]
    return result


def _top_pairs(incidence: TagIncidence, grid: NDArray[np.bool_], mood_tier: str, limit: int) -> list[dict[str, Any]]:
    """The most common co-occurring mood pairs for one tier, ordered by count then by the moods."""
    names = _TIER_HIERARCHY.get(mood_tier, _MOOD_TAG_NAMES[:1])
    values, songs = value_grid(incidence, grid, names, split=False)
    keep = [k for k, value in enumerate(values) if value]
    values = [values[k] for k in keep]
    carried = songs[:, keep].astype(np.int32)
    together = carried.T @ carried
    pairs = [
        (values[i], values[j], int(together[i, j]))
        for i in range(len(values))
        for j in range(i + 1, len(values))
        if together[i, j]
    ]
    pairs.sort(key=lambda pair: (-pair[2], pair[0], pair[1]))
    return [{"mood1": m1, "mood2": m2, "count": count} for m1, m2, count in pairs[:limit]]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def get_mood_correlations(db: Database, namespace: str, top_n: int) -> TagCorrelationData:
    """Mood-to-mood and mood-to-tier correlations over the whole collection.

    Tier tags are every tag name ending in ``_tier``, in name order.
    """
    tier_tag_keys = sorted(name for name in db.library.list_all_tag_names(limit=None) if name.endswith("_tier"))
    incidence = db.library.tag_incidence((*_MOOD_TAG_NAMES, *tier_tag_keys))
    return compute_tag_correlation_matrix(
        ComputeTagCorrelationMatrixParams(
            namespace=namespace,
            top_n=top_n,
            incidence=incidence,
            mood_tag_names=_MOOD_TAG_NAMES,
            tier_tag_keys=tier_tag_keys,
        )
    )


def get_mood_value_counts(db: Database, library: Library | None = None) -> dict[tuple[str, str], int]:
    """How many songs carry each mood tag value: ``{(tag name, value): songs}``.

    Args:
        db: Database instance used to query mood tags.
        library: Optional domain ``Library`` (natural identity) to filter by.

    """
    incidence = _mood_incidence(db, library)
    counts = _tag_counts(incidence)
    result: dict[tuple[str, str], int] = {}
    for column, tag in enumerate(incidence.tags):
        if counts[column]:
            key = (tag.name, str(tag.value))
            result[key] = result.get(key, 0) + int(counts[column])
    return result


def get_mood_coverage(db: Database, library: Library | None = None) -> dict[str, Any]:
    """Compute mood tag coverage as percentage per tier.

    Returns:
        A dict with ``total_files`` and ``tiers`` containing ``tagged``
        and ``percentage`` for each of strict, regular, and loose.

    """
    incidence = _mood_incidence(db, library)
    return _coverage(incidence, incidence.matrix(), get_library_stats(db, library).get("total_files", 0))


def get_mood_balance(db: Database, library: Library | None = None) -> dict[str, Any]:
    """Get the value distribution (balance) for each mood tier.

    Returns:
        A dict with keys ``strict``, ``regular``, ``loose``, each
        containing a list of ``{"mood": ..., "count": ...}`` dicts sorted by
        descending count.  Compound mood values such as ``(happy,sad)`` are
        split into separate entries.

    """
    return _balance(_mood_incidence(db, library))


def compute_mood_analysis(
    db: Database,
    library: Library | None = None,
) -> MoodAnalysisResult:
    """Compute mood analysis: coverage, balance, top pairs, dominant vibes.

    Args:
        db: Database instance.
        library: Optional domain ``Library`` (natural identity) to filter by.

    """
    incidence = _mood_incidence(db, library)
    grid = incidence.matrix()
    coverage = _coverage(incidence, grid, get_library_stats(db, library).get("total_files", 0))
    balance = _balance(incidence)
    top_pairs_by_tier = {tier: _top_pairs(incidence, grid, tier, limit=50) for tier in _TIERS}
    dominant_vibes = compute_dominant_vibes(balance)

    return {
        "coverage": coverage,
        "balance": balance,
        "top_pairs_by_tier": top_pairs_by_tier,
        "dominant_vibes": dominant_vibes,
    }
