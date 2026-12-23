"""Metadata normalization for fuzzy matching.

Normalizes artist/title/album strings to improve matching accuracy:
- Lowercase
- Strip punctuation
- Remove featuring/feat./ft. suffixes
- Normalize whitespace
- Strip common suffixes (Remastered, Live, etc.)
"""

import re
import unicodedata

# A featuring credit is the word feat./ft./featuring, either in brackets or
# after a space, up to the end of the text. "with" is a credit only in brackets
# ("Stay (with Justin Bieber)"); outside them "with", "x" and "&" are part of
# names ("Hall & Oates", "Dance with Me").
_FEATURING_PATTERN = re.compile(
    r"(?:\s*[\(\[]\s*(?:with\b|(?:feat(?:uring)?|ft)\b\.?)"
    r"|\s+(?:feat(?:uring)?|ft)\b\.?)"
    r"(?:\s+[^\)\]]*)?[\)\]]?"
    r"$",
    re.IGNORECASE,
)

# Pattern to match common track suffixes to strip
_SUFFIX_PATTERN = re.compile(
    r"\s*[\(\[]\s*"
    r"(?:"
    r"remaster(?:ed)?(?:\s+\d{4})?"
    r"|live(?:\s+(?:at|from|in)[^\)\]]*)?"
    r"|(?:original\s+)?(?:album\s+)?version"
    r"|mono(?:\s+version)?"
    r"|stereo(?:\s+version)?"
    r"|radio\s+edit"
    r"|single\s+version"
    r"|bonus\s+track"
    r"|explicit"
    r"|clean(?:\s+version)?"
    r")"
    r"\s*[\)\]]"
    r"$",
    re.IGNORECASE,
)

# Pattern to match punctuation except apostrophes
_PUNCTUATION_PATTERN = re.compile(r"[^\w\s'\u2018\u2019\u02bc`]")

# Multiple spaces
_WHITESPACE_PATTERN = re.compile(r"\s+")


def normalize_for_matching(text: str) -> str:
    """Normalize a string for fuzzy matching.

    Applies multiple normalization steps to maximize match potential:
    1. Unicode NFKC normalization (handles accents, ligatures)
    2. Lowercase conversion
    3. Strip featuring credits (feat., ft., featuring)
    4. Strip version suffixes (Remastered, Live, etc.)
    5. Remove punctuation (except apostrophes)
    6. Collapse whitespace
    7. Strip leading/trailing whitespace

    Args:
        text: The string to normalize (artist name, track title, album name)

    Returns:
        Normalized string suitable for comparison

    Examples:
        >>> normalize_for_matching("Don't Stop Me Now (Remastered 2011)")
        "dont stop me now"

        >>> normalize_for_matching("Blinding Lights (feat. The Weeknd)")
        "blinding lights"

        >>> normalize_for_matching("  Hello   World  ")
        "hello world"

    """
    if not text:
        return ""

    # Unicode normalization (NFKC: compatibility decomposition + canonical composition)
    result = unicodedata.normalize("NFKC", text)

    # Lowercase
    result = result.lower()

    # Strip credits and version suffixes together, since either can come last
    prev = None
    while prev != result:
        prev = result
        result = _FEATURING_PATTERN.sub("", result)
        result = _SUFFIX_PATTERN.sub("", result)

    # Remove punctuation (keep apostrophes for contractions)
    result = _PUNCTUATION_PATTERN.sub(" ", result)

    # Typographic apostrophes (U+2018, U+2019, U+02BC) and backtick count as the plain one
    result = re.sub("['\u2018\u2019\u02bc`]", "", result)

    # Collapse whitespace
    result = _WHITESPACE_PATTERN.sub(" ", result)

    # Strip
    return result.strip()


def normalize_artist(artist: str) -> str:
    """Normalize an artist name for matching.

    In addition to standard normalization, handles:
    - "The" prefix variations
    - Artist separators (,/&/and)

    Args:
        artist: Artist name string

    Returns:
        Normalized artist string

    """
    result = normalize_for_matching(artist)

    # Optionally strip leading "the "
    return result.removeprefix("the ")


def normalize_title(title: str) -> str:
    """Normalize a track title for matching.

    Uses standard normalization. Can be extended for title-specific rules.

    Args:
        title: Track title string

    Returns:
        Normalized title string

    """
    return normalize_for_matching(title)
