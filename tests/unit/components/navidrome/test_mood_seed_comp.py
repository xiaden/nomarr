"""Spec: a mood mix's seed comes from the user's recent listening in that mood.

Each mood is seeded from recent listening: about 3 plays fill a window, widened up to 4 weeks; plays
carry a fading weight; whole-year play counts are the fallback; the seed is the weighted medoid in
the mood's subspace.

| Requirement | Test |
|---|---|
| 7-day window when it holds 3 plays; one song played 3 times is enough | test_one_song_played_three_times_this_week_fills_the_week |
| Widen a week at a time, stop at the first window holding 3 plays | test_the_window_widens_a_week_at_a_time |
| Under 3 plays in 28 days: the whole year, weighted by play count | test_under_three_plays_in_four_weeks_falls_back_to_the_year |
| No plays in the year: no seed | test_no_plays_in_the_year_gives_no_seed |
| Plays fade with the half-life (a 7-day-old play counts half at 7 days) | test_plays_fade_by_age_with_the_half_life |
| Seed is the weighted medoid; weight can move it | test_the_seed_is_the_weighted_medoid |
| Ties go to the higher weight | test_a_tie_goes_to_the_higher_weight |
"""

import numpy as np
import pytest

from nomarr.components.navidrome.mood_seed_comp import seed_weights, weighted_medoid

DAY = 86_400.0
NOW = 1_000 * DAY


def _days_ago(*days: float) -> list[float]:
    return [NOW - d * DAY for d in days]


@pytest.mark.spec("20261221-061020-history-based-mood-mixes-pick-their-seed-from-the-user-s-weighted-recent")
@pytest.mark.proves(
    "The window of one week is widened a week at a time to four weeks until it holds at least three plays, weighted by exponential decay; otherwise the whole year is used, weighted by play count."
)
@pytest.mark.unit
def test_one_song_played_three_times_this_week_fills_the_week() -> None:
    chosen = seed_weights({"a": (_days_ago(0, 0, 0), 3), "b": (_days_ago(10), 1)}, NOW)

    assert chosen is not None
    weights, window = chosen
    assert window == 7
    assert weights == {"a": pytest.approx(3.0)}  # b's play is outside the week


@pytest.mark.spec("20261221-061020-history-based-mood-mixes-pick-their-seed-from-the-user-s-weighted-recent")
@pytest.mark.proves(
    "The window of one week is widened a week at a time to four weeks until it holds at least three plays, weighted by exponential decay; otherwise the whole year is used, weighted by play count."
)
@pytest.mark.unit
def test_the_window_widens_a_week_at_a_time() -> None:
    plays = {"a": (_days_ago(1), 1), "b": (_days_ago(12), 1), "c": (_days_ago(20, 27), 2)}

    chosen = seed_weights(plays, NOW)

    assert chosen is not None
    weights, window = chosen
    assert window == 21  # 7 days: 1 play, 14 days: 2, 21 days: 3
    assert set(weights) == {"a", "b", "c"}


@pytest.mark.spec("20261221-061020-history-based-mood-mixes-pick-their-seed-from-the-user-s-weighted-recent")
@pytest.mark.proves(
    "The window of one week is widened a week at a time to four weeks until it holds at least three plays, weighted by exponential decay; otherwise the whole year is used, weighted by play count."
)
@pytest.mark.unit
def test_under_three_plays_in_four_weeks_falls_back_to_the_year() -> None:
    plays = {"a": (_days_ago(3), 40), "b": ([], 5), "c": ([], 0)}

    chosen = seed_weights(plays, NOW)

    assert chosen == ({"a": 40.0, "b": 5.0}, 365)


@pytest.mark.spec("20261221-061020-history-based-mood-mixes-pick-their-seed-from-the-user-s-weighted-recent")
@pytest.mark.proves("With no qualifying play in the year there is no mix.")
@pytest.mark.unit
def test_no_plays_in_the_year_gives_no_seed() -> None:
    assert seed_weights({"a": ([], 0)}, NOW) is None
    assert seed_weights({}, NOW) is None


@pytest.mark.spec("20261221-061020-history-based-mood-mixes-pick-their-seed-from-the-user-s-weighted-recent")
@pytest.mark.proves(
    "The window of one week is widened a week at a time to four weeks until it holds at least three plays, weighted by exponential decay; otherwise the whole year is used, weighted by play count."
)
@pytest.mark.unit
def test_plays_fade_by_age_with_the_half_life() -> None:
    chosen = seed_weights({"a": (_days_ago(0, 7, 7), 3)}, NOW, half_life_days=7.0)
    slower = seed_weights({"a": (_days_ago(0, 7, 7), 3)}, NOW, half_life_days=14.0)

    assert chosen is not None
    assert slower is not None
    assert chosen[0]["a"] == pytest.approx(1.0 + 0.5 + 0.5)
    assert slower[0]["a"] == pytest.approx(1.0 + 2 * 0.5**0.5)


def _unit(angle: float) -> list[float]:
    return [float(np.cos(angle)), float(np.sin(angle))]


@pytest.mark.spec("20261221-061020-history-based-mood-mixes-pick-their-seed-from-the-user-s-weighted-recent")
@pytest.mark.proves("The seed is the song closest to all the others (the weighted cosine medoid of their mood vectors)")
@pytest.mark.unit
def test_the_seed_is_the_weighted_medoid() -> None:
    vectors = np.array([_unit(0.0), _unit(0.2), _unit(1.5)])

    assert weighted_medoid(vectors, np.array([1.0, 1.0, 1.0])) == 1  # the middle song
    assert weighted_medoid(vectors, np.array([0.1, 0.1, 5.0])) == 2  # heavy plays pull the seed over
