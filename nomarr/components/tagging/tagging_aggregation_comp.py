"""Tag aggregation logic — mood tiers and conflict resolution."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from nomarr.components.ml.onnx.ml_known_models_comp import OPPONENT_MAP
from nomarr.helpers.dataclasses.tags_dataclass import Tags
from nomarr.helpers.dto.tagging_dto import BuildTierTermSetsResult

if TYPE_CHECKING:
    from nomarr.helpers.dto.ml_dto import HeadOutput

logger = logging.getLogger(__name__)


def _build_tier_map(
    head_outputs: list[HeadOutput],
) -> dict[str, tuple[str, float, str]]:
    """Build a model_key -> (tier, value, label) map from pre-calibrated HeadOutputs."""
    mood_outputs = [ho for ho in head_outputs if ho.tier is not None]
    logger.debug("[tagging] %s mood outputs with tiers", len(mood_outputs))
    if not mood_outputs:
        logger.debug("[tagging] No mood outputs with tiers, returning empty mood tags")
        return {}
    tier_map: dict[str, tuple[str, float, str]] = {}
    for ho in mood_outputs:
        assert ho.tier is not None
        tier_map[ho.model_key] = (ho.tier, ho.value, ho.label)
    logger.debug("[tagging] Tier map has %s entries", len(tier_map))
    return tier_map


def _compute_suppressed_keys(
    head_outputs: list[HeadOutput],
    opponent_map: dict[str, set[str]],
) -> set[str]:
    """Suppress conflicting mood outputs: within a head the stronger label is kept, opponent pairs of two heads cancel."""
    _tier_rank: dict[str, int] = {
        "high": 3,
        "strict": 3,
        "medium": 2,
        "norm": 2,
        "normal": 2,
        "low": 1,
    }
    tiered = [ho for ho in head_outputs if ho.tier is not None]
    suppressed: set[str] = set()

    by_head: dict[int, list[HeadOutput]] = {}
    for ho in tiered:
        key = id(ho.head)
        by_head.setdefault(key, []).append(ho)

    for group in by_head.values():
        if len(group) <= 1:
            continue
        best = max(group, key=lambda ho: (_tier_rank.get(ho.tier or "", 0), ho.value))
        for ho in group:
            if ho is not best:
                suppressed.add(ho.model_key)
                logger.debug(
                    "[tagging] Intra-head suppress: %s (%s) loses to %s (%s)",
                    ho.model_key,
                    ho.tier,
                    best.model_key,
                    best.tier,
                )

    active = [ho for ho in tiered if ho.model_key not in suppressed]
    for i, ho_a in enumerate(active):
        if ho_a.model_key in suppressed:
            continue
        for ho_b in active[i + 1 :]:
            if ho_b.model_key in suppressed:
                continue
            if id(ho_a.head) == id(ho_b.head):
                continue
            if ho_b.label in opponent_map.get(ho_a.label, set()):
                suppressed.add(ho_a.model_key)
                suppressed.add(ho_b.model_key)
                logger.debug(
                    "[tagging] Cross-head suppress: %s (%s) vs %s (%s)",
                    ho_a.model_key,
                    ho_a.label,
                    ho_b.model_key,
                    ho_b.label,
                )

    return suppressed


def _build_tier_term_sets(
    tier_map: dict[str, tuple[str, float, str]],
    suppressed_keys: set[str],
) -> BuildTierTermSetsResult:
    """Partition tiered outputs into strict, regular, and loose term sets."""
    strict_terms: set[str] = set()
    regular_terms: set[str] = set()
    loose_terms: set[str] = set()
    for model_key, (tier, value, label) in tier_map.items():
        if model_key in suppressed_keys:
            continue
        logger.debug("[tagging] Adding %s=%.3f (%s) to tier '%s'", model_key, value, label, tier)
        if tier in ("high", "strict"):
            strict_terms.add(label)
        elif tier in ("medium", "norm", "normal"):
            regular_terms.add(label)
        else:
            loose_terms.add(label)
    logger.debug(
        "[tagging] Mood aggregation: strict=%s, regular=%s, loose=%s",
        len(strict_terms),
        len(regular_terms),
        len(loose_terms),
    )
    return BuildTierTermSetsResult(strict_terms=strict_terms, regular_terms=regular_terms, loose_terms=loose_terms)


def _make_inclusive_mood_tags(
    strict_terms: set[str], regular_terms: set[str], loose_terms: set[str]
) -> dict[str, list[str]]:
    """Build final mood tag dictionary with inclusive tier expansion (strict < regular < loose)."""
    if strict_terms:
        regular_terms |= strict_terms
        loose_terms |= strict_terms
    if regular_terms:
        loose_terms |= regular_terms
    result: dict[str, list[str]] = {}
    if strict_terms:
        result["mood-strict"] = sorted(strict_terms)
    if regular_terms:
        result["mood-regular"] = sorted(regular_terms)
    if loose_terms:
        result["mood-loose"] = sorted(loose_terms)
    return result


def aggregate_mood_tiers(
    head_outputs: list[HeadOutput],
) -> dict[str, list[str]]:
    """Aggregate HeadOutput objects into mood-strict/regular/loose collections.

    Applies pair conflict suppression: if both sides of a pair (e.g., happy/sad,
    aggressive/relaxed) have tiers, neither is emitted to avoid contradictory tags.
    """
    logger.debug(
        "[tagging] aggregate_mood_tiers called with %s HeadOutput objects",
        len(head_outputs),
    )
    tier_map = _build_tier_map(head_outputs)
    if not tier_map:
        return {}
    suppressed_keys = _compute_suppressed_keys(head_outputs, OPPONENT_MAP)
    tier_sets = _build_tier_term_sets(tier_map, suppressed_keys)
    return _make_inclusive_mood_tags(tier_sets.strict_terms, tier_sets.regular_terms, tier_sets.loose_terms)


def aggregate_mood_tags(head_outputs: list[HeadOutput]) -> Tags | None:
    """Aggregate HeadOutput objects into a ``Tags`` DTO of mood-tier tags.

    Returns ``None`` when no mood tags are generated.
    """
    mood_tags_dict = aggregate_mood_tiers(head_outputs)
    if not mood_tags_dict:
        logger.debug("[tagging] No mood tags generated")
        return None
    logger.debug("[tagging] Generated %d mood tags", len(mood_tags_dict))
    return Tags.from_dict(mood_tags_dict)
