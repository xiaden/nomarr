"""Season dates are read from the ``seasonal_windows`` setting, checked when saved, and applied by month and day.

The dates are settings the user can change.
"""

from __future__ import annotations

import datetime as dt

import pytest

from nomarr.helpers.constants.seasons import DEFAULT_KEPT_OUT, SEASONS
from nomarr.helpers.season_windows_helper import (
    easter,
    kept_out_seasons,
    parse_kept_out,
    parse_season_windows,
    season_windows_or_default,
)


def _run(setting: str, season: str, today: str) -> tuple[str, str]:
    start, end = parse_season_windows(setting)[season].occurrence(dt.date.fromisoformat(today))
    return start.isoformat(), end.isoformat()


def _on(setting: str, season: str, today: str) -> bool:
    return _run(setting, season, today)[0] <= today


@pytest.mark.spec("20261223-055921-season-dates-are-one-setting-of-season-start-and-end-per-season-an-end-b")
@pytest.mark.proves("Fourth of July 06-27 to 07-05, Oktoberfest 09-25 to 09-30, Halloween 10-01 to 10-31")
def test_the_default_dates_are_the_radio_calendar() -> None:
    """The seasonal channel's 2026 schedule, with Christmas kept to its measured end (Jan 2)."""
    assert tuple(parse_season_windows("")) == tuple(SEASONS)
    assert {season: _run("", season, "2026-01-02") for season in SEASONS if season != "christmas"} == {
        "new_year": ("2026-12-30", "2027-01-01"),
        "valentines": ("2026-02-02", "2026-02-15"),
        "mardi_gras": ("2026-02-16", "2026-02-17"),
        "st_patricks": ("2026-03-01", "2026-03-21"),
        "fourth_of_july": ("2026-06-27", "2026-07-05"),
        "oktoberfest": ("2026-09-25", "2026-09-30"),
        "halloween": ("2026-10-01", "2026-10-31"),
    }
    assert _run("", "christmas", "2027-01-02") == ("2026-11-01", "2027-01-02")  # still the run that began in 2026
    assert _run("", "christmas", "2027-01-03") == ("2027-11-01", "2028-01-02")


@pytest.mark.spec("20261223-055921-season-dates-are-one-setting-of-season-start-and-end-per-season-an-end-b")
@pytest.mark.proves("a season missing from the setting takes its default.")
def test_a_season_left_out_keeps_its_default() -> None:
    assert _run("halloween: 10-15 to 11-02", "halloween", "2026-07-01") == ("2026-10-15", "2026-11-02")
    assert _run("halloween: 10-15 to 11-02", "christmas", "2026-07-01") == ("2026-11-01", "2027-01-02")


@pytest.mark.spec("20261223-055921-season-dates-are-one-setting-of-season-start-and-end-per-season-an-end-b")
@pytest.mark.proves("A window whose end is before its start wraps over New Year")
def test_a_window_may_run_over_new_year() -> None:
    setting = "christmas: 12-20 to 01-05"
    assert _on(setting, "christmas", "2026-12-31")
    assert _on(setting, "christmas", "2027-01-05")
    assert not _on(setting, "christmas", "2027-01-06")
    assert not _on(setting, "christmas", "2026-12-19")


@pytest.mark.spec("20261223-055921-season-dates-are-one-setting-of-season-start-and-end-per-season-an-end-b")
@pytest.mark.proves("A date may be written as days from Easter (easter-47), at most 180.")
def test_a_date_can_move_with_easter() -> None:
    known = {2024: "2024-03-31", 2025: "2025-04-20", 2026: "2026-04-05", 2027: "2027-03-28", 2038: "2038-04-25"}
    assert {year: easter(year).isoformat() for year in known} == known
    assert _run("", "mardi_gras", "2027-01-01") == ("2027-02-08", "2027-02-09")  # Shrove Tuesday 2027
    assert _run("mardi_gras: 01-06 to easter-47", "mardi_gras", "2026-01-10") == ("2026-01-06", "2026-02-17")


@pytest.mark.parametrize(
    "text",
    [
        "easter: 03-01 to 04-30",  # unknown season
        "christmas: 11-24",  # no end
        "christmas: 13-01 to 12-26",  # no month 13
        "christmas: 11-31 to 12-26",  # no Nov 31
        "christmas: Nov 24 to Dec 26",  # not MM-DD
        "mardi_gras: easter-400 to easter-47",  # more than half a year from Easter
        "christmas: 11-24 to 12-26 | christmas: 12-01 to 12-02",  # repeated
        "christmas 11-24 to 12-26",  # no colon
    ],
)
@pytest.mark.spec("20261223-055921-season-dates-are-one-setting-of-season-start-and-end-per-season-an-end-b")
@pytest.mark.proves(
    "Saving a value that cannot be read (bad date, unknown or repeated season, wrong shape) is refused with the reason"
)
def test_an_unreadable_setting_is_refused_with_the_reason(text: str) -> None:
    with pytest.raises(ValueError, match=r"\w"):
        parse_season_windows(text)
    # What is already stored never breaks a mix: an unreadable value falls back to the defaults.
    assert season_windows_or_default(text) == parse_season_windows("")


@pytest.mark.spec("20261224-080632-each-season-has-a-switch-in-curate-that-says-whether-its-confirmed-songs")
@pytest.mark.proves("the default is halloween and christmas, and an empty value keeps none out.")
def test_the_kept_out_seasons_are_read_from_one_setting() -> None:
    assert kept_out_seasons(None) == parse_kept_out(DEFAULT_KEPT_OUT) == ("halloween", "christmas")
    assert kept_out_seasons("christmas | new_year") == ("new_year", "christmas")
    assert kept_out_seasons("") == ()  # every song plays all year
    assert kept_out_seasons("christmas", "include") == ()  # one request may let them in
    with pytest.raises(ValueError, match="nonesuch"):
        parse_kept_out("christmas | nonesuch")
    assert kept_out_seasons("nonesuch") == ("halloween", "christmas")
