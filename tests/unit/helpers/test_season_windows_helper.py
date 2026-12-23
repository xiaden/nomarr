"""Season dates are read from the ``seasonal_windows`` setting, checked when saved, and applied by month and day.

the Christmas evidence there was the day after Thanksgiving through Dec 26; the defaults now follow measured
listening (research/season-dates-*-2026-12-23.md). The dates are settings the user can change.
"""

from __future__ import annotations

import datetime as dt

import pytest

from nomarr.helpers.constants.seasons import DEFAULT_SEASON_WINDOWS, SEASONS
from nomarr.helpers.season_windows_helper import parse_season_windows, season_windows_or_default

pytestmark = pytest.mark.spec(
    "20261223-055921-season-dates-are-one-setting-of-season-start-and-end-per-season-an-end-b"
)


def test_the_default_windows_cover_every_season() -> None:
    windows = parse_season_windows(DEFAULT_SEASON_WINDOWS)
    assert tuple(windows) == SEASONS
    assert windows["christmas"].contains(dt.date(2026, 12, 25))
    assert not windows["christmas"].contains(dt.date(2026, 10, 31))
    assert windows["christmas"].contains(dt.date(2026, 11, 1))
    assert windows["christmas"].contains(dt.date(2027, 1, 2))
    assert not windows["christmas"].contains(dt.date(2027, 1, 3))
    assert windows["halloween"].contains(dt.date(2026, 10, 31))
    assert not windows["halloween"].contains(dt.date(2026, 11, 1))


def test_a_season_left_out_keeps_its_default_and_an_empty_setting_is_all_defaults() -> None:
    assert parse_season_windows("") == parse_season_windows(DEFAULT_SEASON_WINDOWS)
    windows = parse_season_windows("halloween: 10-15 to 11-02")
    assert windows["halloween"].start_text() == "10-15"
    assert windows["halloween"].end_text() == "11-02"
    assert windows["christmas"] == parse_season_windows(DEFAULT_SEASON_WINDOWS)["christmas"]


def test_a_window_may_run_over_new_year() -> None:
    window = parse_season_windows("christmas: 12-20 to 01-05")["christmas"]
    assert window.contains(dt.date(2026, 12, 31))
    assert window.contains(dt.date(2027, 1, 5))
    assert not window.contains(dt.date(2027, 1, 6))
    assert not window.contains(dt.date(2026, 12, 19))


@pytest.mark.parametrize(
    "text",
    [
        "easter: 03-01 to 04-30",  # unknown season
        "christmas: 11-24",  # no end
        "christmas: 13-01 to 12-26",  # no month 13
        "christmas: 11-31 to 12-26",  # no Nov 31
        "christmas: Nov 24 to Dec 26",  # not MM-DD
        "christmas: 11-24 to 12-26 | christmas: 12-01 to 12-02",  # repeated
        "christmas 11-24 to 12-26",  # no colon
    ],
)
def test_an_unreadable_setting_is_refused_with_the_reason(text: str) -> None:
    with pytest.raises(ValueError, match=r"\w"):
        parse_season_windows(text)
    # What is already stored never breaks a mix: an unreadable value falls back to the defaults.
    assert season_windows_or_default(text) == parse_season_windows(DEFAULT_SEASON_WINDOWS)


def test_february_29_is_a_valid_day_of_a_window() -> None:
    window = parse_season_windows("halloween: 02-29 to 03-02")["halloween"]
    assert window.contains(dt.date(2028, 2, 29))
    assert window.next_start(dt.date(2027, 1, 1)) == dt.date(2027, 2, 28)


def test_days_until_the_next_start() -> None:
    window = parse_season_windows(DEFAULT_SEASON_WINDOWS)["christmas"]
    assert window.next_start(dt.date(2026, 10, 1)) == dt.date(2026, 11, 1)
    assert window.next_start(dt.date(2026, 11, 1)) == dt.date(2026, 11, 1)
    assert window.next_start(dt.date(2027, 1, 3)) == dt.date(2027, 11, 1)
