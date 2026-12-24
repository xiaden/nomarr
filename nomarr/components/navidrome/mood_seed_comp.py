"""Pick a mood mix's seed from a user's recent listening, per mood.

Each mood is seeded from recent listening instead of one rotating track. About 3 plays decide when a
window holds enough, 4 weeks cap how far it widens, plays carry a fading weight, and songs from last
night's mix stay eligible as seeds so a liked mix reinforces itself. The 1-week half-life is a setting
(``mood_mix_half_life_days``).

Rule, for one mood, over the songs that carry it (the mood mix candidate gate):
1. Window: the last 7 days, widened a week at a time until it holds at least 3 plays of those songs
   (raw plays: one song played 3 times is enough), up to 28 days.
2. Inside the window each play counts ``0.5 ** (age_days / half_life_days)``; a song's weight is the sum.
3. Fewer than 3 plays in 28 days: the whole year, each song weighted by its plain play count.
4. Seed: the weighted medoid of those songs' vectors for the mood (the song whose summed weighted
   cosine to all of them is highest; ties go to the higher weight).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, TypeVar

import numpy as np

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

MIN_SEED_PLAYS = 3
WINDOW_STEP_DAYS = 7
MAX_WINDOW_DAYS = 28
YEAR_DAYS = 365
DEFAULT_SEED_HALF_LIFE_DAYS = 7.0
_SECONDS_PER_DAY = 86_400.0

K = TypeVar("K")


def seed_weights[K](
    plays: Mapping[K, tuple[Sequence[float], int]],
    now: float,
    half_life_days: float = DEFAULT_SEED_HALF_LIFE_DAYS,
) -> tuple[dict[K, float], int] | None:
    """Weights per song and the window used (7, 14, 21, 28 or 365 days); ``None`` when the year has no plays.

    ``plays`` maps each song that carries the mood to (its play times in unix seconds, at least those of
    the last 28 days; its play count over the year). A play time after ``now`` counts as age 0.
    """
    ages = {song: [max(0.0, (now - t) / _SECONDS_PER_DAY) for t in times] for song, (times, _) in plays.items()}
    for window in range(WINDOW_STEP_DAYS, MAX_WINDOW_DAYS + 1, WINDOW_STEP_DAYS):
        inside = {song: [a for a in song_ages if a <= window] for song, song_ages in ages.items()}
        if sum(len(a) for a in inside.values()) >= MIN_SEED_PLAYS:
            weights = {
                song: sum(0.5 ** (a / half_life_days) for a in song_ages)
                if half_life_days > 0
                else float(len(song_ages))
                for song, song_ages in inside.items()
                if song_ages
            }
            return weights, window
    yearly = {song: float(max(count, len(ages[song]))) for song, (_, count) in plays.items()}
    yearly = {song: weight for song, weight in yearly.items() if weight > 0}
    return (yearly, YEAR_DAYS) if yearly else None


def weighted_medoid(vectors: np.ndarray, weights: np.ndarray) -> int:
    """Row of ``vectors`` (unit rows) with the highest weighted cosine sum to all rows; ties to higher weight."""
    vectors = np.asarray(vectors, dtype=np.float64)
    weights = np.asarray(weights, dtype=np.float64)
    pull = (vectors @ vectors.T) @ weights
    best = pull.max()
    tied = np.flatnonzero(np.isclose(pull, best, rtol=0.0, atol=1e-9))
    return int(tied[np.argmax(weights[tied])])
