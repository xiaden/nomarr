"""Seasons whose songs are kept out of everyday mixes, their default dates and the words that point to them.

Christmas first, other seasons (Halloween and so on) later; the Christmas window evidence there is "the day
after Thanksgiving through Dec 26", replaced by measured listening (research/season-dates-*-2026-12-23.md,
asked for by the maintainer 2026-12-23). The dates below are defaults the user changes in Settings
(``seasonal_windows``). The word lists are evidence for suggestions only: a suggestion changes no mix until
the user accepts it.
"""

from __future__ import annotations

SEASONAL_SONGS_DESCRIPTION = (
    "'exclude' (the default) leaves songs confirmed as seasonal out of the result; 'include' lets them in."
)

SEASON_CHRISTMAS = "christmas"
SEASON_HALLOWEEN = "halloween"

#: Every season Nomarr knows, in the order they are listed.
SEASONS: tuple[str, ...] = (SEASON_CHRISTMAS, SEASON_HALLOWEEN)

SEASON_LABELS: dict[str, str] = {SEASON_CHRISTMAS: "Christmas", SEASON_HALLOWEEN: "Halloween"}

#: Default windows, as the ``seasonal_windows`` setting is written: ``season: MM-DD to MM-DD | season: ...``.
#: Christmas: holiday streams nearly double the week ending Nov 3 and jump 70% day over day on Nov 1
#: (Luminate, US 2022); they hold until Jan 2 and drop after New Year's Eve (Chartmetric, Spotify 2022-2024).
#: Halloween: streams jump about 2x on Oct 1 (Spotify, US 2021 and 2024) and hand over to Christmas on Nov 1.
#: An end before the start runs into the next year.
DEFAULT_SEASON_WINDOWS = "christmas: 11-01 to 01-02 | halloween: 10-01 to 10-31"

#: Status of a song's season mark.
MARK_CONFIRMED = "confirmed"  # someone marked it, or accepted a suggestion: it affects mixes
MARK_SUGGESTED = "suggested"  # evidence found it; waits for review, affects nothing
MARK_REJECTED = "rejected"  # someone said no; never suggested again for the song

#: Where a mark came from, most trusted first.
SOURCE_USER = "user"
SOURCE_TAG = "tag"  # a seasonal genre tag in the file
SOURCE_TEXT = "text"  # a seasonal word in the title or album
SOURCE_SOUND = "sound"  # sound-alike of songs already marked
#: Sources a scan finds and finds again; a suggestion from anything else (a person) survives a scan.
SCAN_SOURCES = (SOURCE_TAG, SOURCE_TEXT, SOURCE_SOUND)

#: A genre tag counts as seasonal when it equals one of these (case and spacing ignored) or has one as a whole
#: word. "holiday" with no season word is read as Christmas, the season the issue names for it.
SEASON_GENRE_WORDS: dict[str, tuple[str, ...]] = {
    SEASON_CHRISTMAS: ("christmas", "xmas", "holiday", "noel", "yule", "yuletide", "weihnachten", "navidad"),
    SEASON_HALLOWEEN: ("halloween",),
}

#: Whole words or phrases in a title or album that point to a season. Kept narrow on purpose: "santa",
#: "snowman", "zombie" and "witches" are also songs about other things.
SEASON_TEXT_PHRASES: dict[str, tuple[str, ...]] = {
    SEASON_CHRISTMAS: (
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
    SEASON_HALLOWEEN: ("halloween", "trick or treat", "monster mash", "spooky scary", "haunted house"),
}

#: Songs marked for a season before sound similarity makes suggestions for it.
SOUND_MIN_MARKED = 20

#: Most marked songs whose vectors form a season's sound centre (the first by path, so a scan is repeatable).
SOUND_SEED_MAX = 300

#: Sound-alike suggestions made per season in one scan (the nearest to the marked songs' centre).
SOUND_SUGGESTIONS_PER_SEASON = 100

#: Songs a review page lists at a time.
SEASONAL_PAGE_SIZE = 50

#: Songs one marking request may carry.
SEASONAL_MARK_MAX = 500

#: Most songs one "accept all" may change at once (a season's suggestions never run past this in practice).
SEASONAL_BULK_MAX = 5000
