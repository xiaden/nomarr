"""Seasonal facade: season dates, the in-season state and the review decisions that guard the marks.

Proves that ``seasons()`` reports each season's dates from the ``seasonal_windows`` setting with the in-season
state and days until it starts (an unreadable setting falls back to the defaults), and that the date parser
(which the settings service runs on save) refuses a value it cannot read.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest

from nomarr.facades.seasonal import SeasonalFacade
from nomarr.helpers.dataclasses.season_dataclass import SeasonCount
from nomarr.helpers.season_windows_helper import parse_season_windows

if TYPE_CHECKING:
    from nomarr.helpers.dto.seasonal_dto import SeasonInfo


def _facade(dates: str = "", counts: list[SeasonCount] | None = None, kept_out: str | None = None) -> SeasonalFacade:
    settings: dict[str, str | None] = {"seasonal_windows": dates, "seasonal_kept_out": kept_out}
    config = MagicMock()
    config.get.side_effect = settings.get
    config.set.side_effect = settings.__setitem__
    db = MagicMock()
    db.seasonal.count_marks.return_value = counts or []
    return SeasonalFacade(db, config)


def _by_name(facade: SeasonalFacade, today: dt.date) -> dict[str, SeasonInfo]:
    return {s["season"]: s for s in facade.seasons(today=today)}


@pytest.mark.spec("20261224-131634-a-holiday-s-songs-appear-in-that-holiday-s-mix-and-the-user-says-for-eac")
@pytest.mark.proves("builds a mix for each while it is on")
@pytest.mark.unit
def test_seasons_report_dates_in_season_state_and_confirmed_songs() -> None:
    facade = _facade(
        "christmas: 11-24 to 12-26 | halloween: 10-01 to 10-31",
        [SeasonCount("christmas", "confirmed", "tag", 12), SeasonCount("christmas", "suggested", "tag", 90)],
    )
    seasons = _by_name(facade, dt.date(2026, 12, 1))
    christmas, halloween = seasons["christmas"], seasons["halloween"]
    assert (christmas["season"], christmas["in_season"], christmas["songs"]) == ("christmas", True, 12)
    assert (christmas["start"], christmas["end"]) == ("11-24", "12-26")
    assert halloween["in_season"] is False
    assert halloween["days_until_start"] == (dt.date(2027, 10, 1) - dt.date(2026, 12, 1)).days


@pytest.mark.spec("20261225-230758-an-unreadable-season-setting-is-refused-when-saved-and-falls-back-when-s")
@pytest.mark.proves("a stored value that cannot be read falls back to the defaults")
@pytest.mark.unit
def test_an_unreadable_setting_falls_back_to_the_default_dates() -> None:
    assert _by_name(_facade("not a window"), dt.date(2026, 12, 25))["christmas"]["in_season"] is True


@pytest.mark.spec("20261225-230702-the-user-says-for-each-holiday-whether-its-songs-stay-out-of-everyday-mi")
@pytest.mark.proves(
    "For each holiday the user chooses whether its confirmed songs stay out of everyday mixes and the taste profile"
)
@pytest.mark.unit
def test_each_season_has_its_own_switch_for_the_everyday_pool() -> None:
    facade = _facade()
    today = dt.date(2026, 12, 1)
    assert [name for name, s in _by_name(facade, today).items() if s["kept_out"]] == ["halloween", "christmas"]
    facade.keep_out("halloween", False)
    facade.keep_out("new_year", True)
    assert [name for name, s in _by_name(facade, today).items() if s["kept_out"]] == ["new_year", "christmas"]
    with pytest.raises(ValueError, match="nonesuch"):
        facade.keep_out("nonesuch", True)


@pytest.mark.spec("20261225-230758-an-unreadable-season-setting-is-refused-when-saved-and-falls-back-when-s")
@pytest.mark.proves("Saving a value that cannot be read is refused with the reason")
@pytest.mark.unit
def test_a_setting_that_cannot_be_read_is_refused_with_a_reason() -> None:
    with pytest.raises(ValueError, match=r"\S"):
        parse_season_windows("christmas: 13-40 to 12-26")


@pytest.mark.spec("20261225-230703-accepting-all-suggestions-covers-those-not-yet-loaded")
@pytest.mark.proves("Accepting all accepts every suggestion, not only the ones already loaded.")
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
