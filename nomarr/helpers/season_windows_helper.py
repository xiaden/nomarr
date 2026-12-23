"""Read, check and apply the season windows setting (``seasonal_windows``).

The setting reads ``season: MM-DD to MM-DD | season: MM-DD to MM-DD``. A season it leaves out keeps its
default; an end before the start runs into the next year (``12-20 to 01-05``). Pure functions; the
dates carry no year, so a window repeats every year.
"""

from __future__ import annotations

import datetime as dt
import logging
from dataclasses import dataclass

from nomarr.helpers.constants.seasons import DEFAULT_SEASON_WINDOWS, SEASONS

logger = logging.getLogger(__name__)

_LEAP_YEAR = 2024  # a year with Feb 29, so every month-day pair a user can write is checked


@dataclass(frozen=True, slots=True)
class SeasonWindow:
    """The days of the year a season is in season, as (month, day) pairs, both ends included."""

    start: tuple[int, int]
    end: tuple[int, int]

    def contains(self, day: dt.date) -> bool:
        """Whether *day* falls inside the window (a window may run over New Year)."""
        today = (day.month, day.day)
        if self.start <= self.end:
            return self.start <= today <= self.end
        return today >= self.start or today <= self.end

    def start_text(self) -> str:
        """``MM-DD`` of the first day."""
        return f"{self.start[0]:02d}-{self.start[1]:02d}"

    def end_text(self) -> str:
        """``MM-DD`` of the last day."""
        return f"{self.end[0]:02d}-{self.end[1]:02d}"

    def next_start(self, day: dt.date) -> dt.date:
        """The first day of the next occurrence of the window that starts after *day* (or today's, if it starts today)."""
        for year in (day.year, day.year + 1):
            start = _date_in(year, self.start)
            if start >= day:
                return start
        return _date_in(day.year + 2, self.start)  # unreachable for valid input; keeps the type total


def _date_in(year: int, month_day: tuple[int, int]) -> dt.date:
    month, day = month_day
    if month == 2 and day == 29 and not _is_leap(year):
        return dt.date(year, 2, 28)
    return dt.date(year, month, day)


def _is_leap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def _month_day(text: str, *, season: str) -> tuple[int, int]:
    parts = text.strip().split("-")
    try:
        month, day = (int(part) for part in parts)
        dt.date(_LEAP_YEAR, month, day)
    except ValueError:
        msg = f"{season}: '{text.strip()}' is not a date written MM-DD (for example 11-24)."
        raise ValueError(msg) from None
    return month, day


def parse_season_windows(setting: str) -> dict[str, SeasonWindow]:
    """Every season's window from the setting text; seasons the text omits get their default.

    Raises:
        ValueError: with the reason, when a season is unknown or repeated, or a date is not ``MM-DD``.

    """
    windows: dict[str, SeasonWindow] = {}
    seen: set[str] = set()
    for entry in (setting or "").split("|"):
        if not entry.strip():
            continue
        season, separator, span = entry.partition(":")
        season = season.strip().lower()
        if not separator or season not in SEASONS:
            msg = f"'{entry.strip()}' is not 'season: MM-DD to MM-DD'; the seasons are {', '.join(SEASONS)}."
            raise ValueError(msg)
        if season in seen:
            msg = f"{season} is listed twice."
            raise ValueError(msg)
        seen.add(season)
        start, to, end = span.partition(" to ")
        if not to:
            msg = f"{season}: write the dates as 'MM-DD to MM-DD'."
            raise ValueError(msg)
        windows[season] = SeasonWindow(_month_day(start, season=season), _month_day(end, season=season))
    for season, window in _defaults().items():
        windows.setdefault(season, window)
    return {season: windows[season] for season in SEASONS}


def _defaults() -> dict[str, SeasonWindow]:
    return parse_season_windows_strict(DEFAULT_SEASON_WINDOWS)


def parse_season_windows_strict(setting: str) -> dict[str, SeasonWindow]:
    """The windows written in *setting* only (no defaults added); the defaults' own reader."""
    windows: dict[str, SeasonWindow] = {}
    for entry in setting.split("|"):
        season, _, span = entry.partition(":")
        start, _, end = span.partition(" to ")
        windows[season.strip()] = SeasonWindow(_month_day(start, season=season), _month_day(end, season=season))
    return windows


def season_windows_or_default(setting: str) -> dict[str, SeasonWindow]:
    """The windows for *setting*, or the defaults when it cannot be read (it is validated when saved)."""
    try:
        return parse_season_windows(setting)
    except ValueError as exc:
        logger.warning("[seasonal] Season dates setting cannot be read (%s); using the default dates", exc)
        return parse_season_windows_strict(DEFAULT_SEASON_WINDOWS)
