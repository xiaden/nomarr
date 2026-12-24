"""Seasons Nomarr knows: their default dates, the words that point to them and where a mark can come from.

The holidays are those of the seasonal channel Music Choice runs, with its 2026 dates (musicchoice.com, Sounds
of the Seasons schedule); weather seasons, Christmas in July and the one-day Memorial Day (the same songs as
the Fourth of July) are left out. Christmas keeps its measured end (see ``SEASONS``). The user changes the
dates in Settings (``seasonal_windows``), and a toggle per holiday says whether its songs stay in the everyday
pool. Words are evidence for suggestions only: a suggestion changes no mix until the user accepts it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, get_args

SEASONAL_SONGS_DESCRIPTION = (
    "'exclude' (the default) leaves out songs confirmed for a season the admin keeps out of everyday mixes; "
    "'include' lets them in."
)

SeasonName = Literal[
    "new_year", "valentines", "mardi_gras", "st_patricks", "fourth_of_july", "oktoberfest", "halloween", "christmas"
]


@dataclass(frozen=True, slots=True)
class Season:
    """What Nomarr knows about one season."""

    label: str
    #: Default dates as the ``seasonal_windows`` setting is written: ``MM-DD to MM-DD``, or days from Easter.
    dates: str
    #: Whole words or phrases of a genre tag that name the season.
    genre_words: tuple[str, ...]
    #: Whole words or phrases of a title or album that point to it. Kept narrow on purpose: "santa", "snowman",
    #: "zombie" and "valentine" are also songs about other things.
    text_phrases: tuple[str, ...]


#: Every season, in the order of the year. Christmas: holiday streams nearly double the week ending Nov 3 and
#: jump 70% day over day on Nov 1 (Luminate, US 2022); they hold until Jan 2 and drop after New Year's Eve
#: (Chartmetric, Spotify 2022-2024). Halloween: streams jump about 2x on Oct 1 (Spotify, US 2021 and 2024) and
#: hand over to Christmas on Nov 1. Mardi Gras is the day before Ash Wednesday, 47 days before Easter.
SEASONS: dict[str, Season] = {
    "new_year": Season(
        "New Year's",
        "12-30 to 01-01",
        ("new year", "new years", "new year's"),
        ("new year", "new years", "new year's", "auld lang syne"),
    ),
    "valentines": Season(
        "Valentine's Day",
        "02-02 to 02-15",
        ("valentine", "valentines", "valentine's"),
        ("valentine's day", "valentines day"),
    ),
    "mardi_gras": Season("Mardi Gras", "easter-48 to easter-47", ("mardi gras",), ("mardi gras",)),
    "st_patricks": Season(
        "St. Patrick's Day",
        "03-01 to 03-21",
        ("st. patrick's", "st patrick's", "st patricks", "saint patrick's"),
        ("st. patrick's day", "st patrick's day", "st patricks day", "saint patrick's day"),
    ),
    "fourth_of_july": Season(
        "Fourth of July",
        "06-27 to 07-05",
        ("fourth of july", "4th of july", "independence day", "patriotic"),
        ("fourth of july", "4th of july", "independence day"),
    ),
    "oktoberfest": Season("Oktoberfest", "09-25 to 09-30", ("oktoberfest",), ("oktoberfest",)),
    "halloween": Season(
        "Halloween",
        "10-01 to 10-31",
        ("halloween",),
        ("halloween", "trick or treat", "monster mash", "spooky scary", "haunted house"),
    ),
    # A genre "holiday" with no season word is read as Christmas, the season issue #241 names for it.
    "christmas": Season(
        "Christmas",
        "11-01 to 01-02",
        ("christmas", "xmas", "holiday", "noel", "yule", "yuletide", "weihnachten", "navidad"),
        (
            "christmas",
            "xmas",
            "jingle bell",
            "jingle bells",
            "silent night",
            "sleigh ride",
            "santa claus",
            "winter wonderland",
            "mistletoe",
            "rudolph",
            "tannenbaum",
            "noel",
            "bethlehem",
            "o holy night",
        ),
    ),
}

if tuple(SEASONS) != get_args(SeasonName):
    msg = "SEASONS and SeasonName must name the same seasons in the same order."
    raise RuntimeError(msg)

#: Seasons whose songs stay out of everyday mixes unless the user lets them in (``seasonal_kept_out``).
DEFAULT_KEPT_OUT = "halloween | christmas"

#: Status of a song's season mark.
MARK_CONFIRMED = "confirmed"  # someone marked it, or accepted a suggestion: it affects mixes
MARK_SUGGESTED = "suggested"  # evidence found it; waits for review, affects nothing
MARK_REJECTED = "rejected"  # someone said no; never suggested again for the song

#: Where a mark came from, most trusted first.
SOURCE_USER = "user"
SOURCE_TAG = "tag"  # a seasonal genre tag, and the title or album says the same
SOURCE_LIST = "list"  # a well-known song or album of the season (components/seasonal/holiday_songs.json)
SOURCE_TEXT = "text"  # a seasonal word in the title or album
#: Only a seasonal genre tag. Weakest: taggers copy one genre list onto every song of an artist or box set. Of the
#: songs reviewed by 2026-12-24, such a tag was right for 19 of 42, and for 175 of 175 when the title or album agreed.
SOURCE_GENRE_ONLY = "genre"

EvidenceSource = Literal["user", "tag", "list", "text", "genre"]

#: Songs a review page lists at a time.
SEASONAL_PAGE_SIZE = 50

#: Songs one marking request may carry.
SEASONAL_MARK_MAX = 500

#: Most songs one "accept all" may change at once (a season's suggestions never run past this in practice).
SEASONAL_BULK_MAX = 5000
