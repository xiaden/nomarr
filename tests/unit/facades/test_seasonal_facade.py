"""Seasonal facade: season dates, the in-season state and the review decisions that guard the marks.

Proves that ``seasons()`` reports each season's dates from the ``seasonal_windows`` setting with the in-season
state and days until it starts (an unreadable setting falls back to the defaults), and that the date parser
(which the settings service runs on save) refuses a value it cannot read.
"""

from __future__ import annotations

import datetime as dt
from unittest.mock import MagicMock

import pytest

from nomarr.facades.seasonal import SeasonalFacade
from nomarr.helpers.dataclasses.season_dataclass import SeasonCount
from nomarr.helpers.season_windows_helper import parse_season_windows


def _facade(setting: str, counts: list[SeasonCount] | None = None) -> SeasonalFacade:
    config = MagicMock()
    config.get.return_value = setting
    db = MagicMock()
    db.seasonal.count_marks.return_value = counts or []
    return SeasonalFacade(db, config)


@pytest.mark.spec("20261223-055921-season-dates-are-one-setting-of-season-start-and-end-per-season-an-end-b")
@pytest.mark.unit
def test_seasons_report_dates_in_season_state_and_confirmed_songs() -> None:
    facade = _facade(
        "christmas: 11-24 to 12-26 | halloween: 10-01 to 10-31",
        [SeasonCount("christmas", "confirmed", "tag", 12), SeasonCount("christmas", "suggested", "tag", 90)],
    )
    christmas, halloween = facade.seasons(today=dt.date(2026, 12, 1))
    assert (christmas["season"], christmas["in_season"], christmas["songs"]) == ("christmas", True, 12)
    assert (christmas["start"], christmas["end"]) == ("11-24", "12-26")
    assert halloween["in_season"] is False
    assert halloween["days_until_start"] == (dt.date(2027, 10, 1) - dt.date(2026, 12, 1)).days


@pytest.mark.spec("20261223-055921-season-dates-are-one-setting-of-season-start-and-end-per-season-an-end-b")
@pytest.mark.unit
def test_an_unreadable_setting_falls_back_to_the_default_dates() -> None:
    christmas, _ = _facade("not a window").seasons(today=dt.date(2026, 12, 25))
    assert christmas["in_season"] is True


@pytest.mark.spec("20261223-055921-season-dates-are-one-setting-of-season-start-and-end-per-season-an-end-b")
@pytest.mark.unit
def test_a_setting_that_cannot_be_read_is_refused_with_a_reason() -> None:
    with pytest.raises(ValueError, match=r"\S"):
        parse_season_windows("christmas: 13-40 to 12-26")


@pytest.mark.spec("20261223-055921-seasonal-suggestions-are-reviewed-in-curate-accept-reject-mark-yourself-")
@pytest.mark.unit
def test_confirm_all_goes_past_one_batch(monkeypatch: pytest.MonkeyPatch) -> None:
    """Mark all confirms every suggestion, not just the first SEASONAL_BULK_MAX."""
    monkeypatch.setattr("nomarr.facades.seasonal.SEASONAL_BULK_MAX", 3)
    facade = _facade("")
    seasonal = facade._db.seasonal  # type: ignore[attr-defined]
    marks = [MagicMock(song=f"s{i}") for i in range(3)]
    seasonal.list_marks.side_effect = [(5, marks), (2, marks[:2])]
    seasonal.change_status.side_effect = [3, 2]

    assert facade.confirm_all("christmas", None) == 5
    assert seasonal.change_status.call_count == 2
