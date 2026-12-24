"""Read, check and apply the season settings: the dates (``seasonal_windows``) and the kept-out seasons.

The dates read ``season: MM-DD to MM-DD | season: MM-DD to MM-DD``. A season the setting leaves out keeps its
default; an end before the start runs into the next year (``12-20 to 01-05``). A date can also be a number of
days before or after Easter (``easter-47``), for a holiday that moves with it. Pure functions; the dates
carry no year, so a window repeats every year.

The kept-out seasons (``seasonal_kept_out``) read ``season | season``; empty keeps none out.
"""

from __future__ import annotations

import datetime as dt
import logging
import re
from dataclasses import dataclass
from typing import Literal

from nomarr.helpers.constants.seasons import DEFAULT_KEPT_OUT, SEASONS

logger = logging.getLogger(__name__)

_LEAP_YEAR = 2024  # a year with Feb 29, so every month-day pair a user can write is checked
_EASTER = re.compile(r"easter\s*(?:([+-])\s*(\d{1,3}))?$", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class SeasonDay:
    """A day that comes every year: a month and day, or a number of days from Easter."""

    month: int = 0
    day: int = 0
    from_easter: int | None = None

    def in_year(self, year: int) -> dt.date:
        """The day in *year* (Feb 29 is Feb 28 in a year without one)."""
        if self.from_easter is not None:
            return easter(year) + dt.timedelta(days=self.from_easter)
        if (self.month, self.day) == (2, 29) and not _is_leap(year):
            return dt.date(year, 2, 28)
        return dt.date(year, self.month, self.day)


@dataclass(frozen=True, slots=True)
class SeasonWindow:
    """The days of the year a season is in season, both ends included."""

    start: SeasonDay
    end: SeasonDay

    def occurrence(self, today: dt.date) -> tuple[dt.date, dt.date]:
        """First and last day of the season's current run, or of its next one when it is not on *today*."""
        for year in (today.year - 1, today.year, today.year + 1):
            start, end = self.start.in_year(year), self.end.in_year(year)
            if end < start:
                end = self.end.in_year(year + 1)
            if end >= today:
                return start, end
        msg = "a window has an end at most a year after its start"
        raise AssertionError(msg)


def easter(year: int) -> dt.date:
    """Easter Sunday of *year* in the Gregorian calendar (the anonymous algorithm, Meeus/Jones/Butcher)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    weekday = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * weekday) // 451
    month, day = divmod(h + weekday - 7 * m + 114, 31)
    return dt.date(year, month, day + 1)


def _is_leap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def _season_day(text: str, *, season: str) -> SeasonDay:
    moving = _EASTER.fullmatch(text.strip())
    if moving:
        days = int(moving[2] or 0)
        if days <= 180:  # further off, the day would fall in another year
            return SeasonDay(from_easter=-days if moving[1] == "-" else days)
    try:
        month, day = (int(part) for part in text.strip().split("-"))
        dt.date(_LEAP_YEAR, month, day)
    except ValueError:
        msg = f"{season}: '{text.strip()}' is not a date written MM-DD (for example 11-24) or easter-47."
        raise ValueError(msg) from None
    return SeasonDay(month, day)


def _window(text: str, *, season: str) -> SeasonWindow:
    start, to, end = text.partition(" to ")
    if not to:
        msg = f"{season}: write the dates as 'MM-DD to MM-DD'."
        raise ValueError(msg)
    return SeasonWindow(_season_day(start, season=season), _season_day(end, season=season))


def parse_season_windows(setting: str) -> dict[str, SeasonWindow]:
    """Every season's window from the setting text; seasons the text omits get their default.

    Raises:
        ValueError: with the reason, when a season is unknown or repeated, or a date cannot be read.

    """
    windows: dict[str, SeasonWindow] = {}
    for entry in (setting or "").split("|"):
        if not entry.strip():
            continue
        season, separator, span = entry.partition(":")
        season = season.strip().lower()
        if not separator or season not in SEASONS:
            msg = f"'{entry.strip()}' is not 'season: MM-DD to MM-DD'; the seasons are {', '.join(SEASONS)}."
            raise ValueError(msg)
        if season in windows:
            msg = f"{season} is listed twice."
            raise ValueError(msg)
        windows[season] = _window(span, season=season)
    return {key: windows.get(key) or _window(season.dates, season=key) for key, season in SEASONS.items()}


def season_windows_or_default(setting: str) -> dict[str, SeasonWindow]:
    """The windows for *setting*, or the defaults when it cannot be read (it is validated when saved)."""
    try:
        return parse_season_windows(setting)
    except ValueError as exc:
        logger.warning("[seasonal] Season dates setting cannot be read (%s); using the default dates", exc)
        return parse_season_windows("")


def parse_kept_out(setting: str) -> tuple[str, ...]:
    """The seasons whose songs stay out of everyday mixes, in the order of the year.

    Raises:
        ValueError: with the reason, when a season is unknown.

    """
    named = {entry.strip().lower() for entry in (setting or "").split("|") if entry.strip()}
    if unknown := named - SEASONS.keys():
        msg = f"Unknown season: {', '.join(sorted(unknown))}; the seasons are {', '.join(SEASONS)}."
        raise ValueError(msg)
    return tuple(season for season in SEASONS if season in named)


def kept_out_seasons(setting: object, seasonal_songs: Literal["exclude", "include"] = "exclude") -> tuple[str, ...]:
    """The seasons whose songs a request leaves out: those of *setting*, or none when the request lets them in.

    A setting that is missing or cannot be read (it is validated when saved) gives the default.
    """
    if seasonal_songs == "include":
        return ()
    try:
        return parse_kept_out(DEFAULT_KEPT_OUT if setting is None else str(setting))
    except ValueError as exc:
        logger.warning("[seasonal] Kept-out seasons setting cannot be read (%s); using the default", exc)
        return parse_kept_out(DEFAULT_KEPT_OUT)
