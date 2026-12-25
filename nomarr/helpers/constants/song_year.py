"""Which years count as a song's year."""

MIN_REAL_YEAR = 1000
"""A year below this is no year: Lidarr writes 0001-01-01 when it does not know a date."""

YEAR_TAG_SOURCES = ("original_year", "original_date", "year", "date")
"""Normalized tags a song's year is read from, in order: the original first, the release only after it."""
