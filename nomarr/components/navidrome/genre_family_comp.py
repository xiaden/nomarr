"""Group genre tags into broad families, so genre mixes are one per family, not one per tag.

Without families, neighbouring genres each get a mix of their own (death metal, heavy metal, melodic death
metal, metal, power metal and symphonic metal). The families are a fixed list in Settings; a tag joins the
family named in it, otherwise the family its songs are most often also tagged with.

The list is the setting ``pp_genre_families``: ``Family: keyword, keyword | Family: ...``. A tag joins the
FIRST family in list order that has a keyword starting one of the tag's words ("Melodic Death Metal" and
"Metalcore" start a word with "metal"; "Trap" does not start with "rap"), so specific families go before
broad ones (Hip Hop before Pop puts "Pop Rap" in Hip Hop). A tag with no keyword joins the family most
often carried by the same songs, weighted by plays; failing that it stays its own family. An empty
setting keeps one mix per tag.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import TYPE_CHECKING, TypeVar

from nomarr.helpers.constants.genre_families import DEFAULT_GENRE_FAMILIES

__all__ = ["DEFAULT_GENRE_FAMILIES", "assign_families", "family_named_in", "parse_families"]

if TYPE_CHECKING:
    from collections.abc import Hashable, Mapping


K = TypeVar("K", bound="Hashable")

_SPLIT_WORDS = re.compile(r"[\s\-/&,+]+")


def _words(text: str) -> str:
    return " " + " ".join(w for w in _SPLIT_WORDS.split(text.casefold()) if w) + " "


def parse_families(text: str) -> list[tuple[str, list[str]]]:
    """``Family: kw, kw | ...`` -> [(family, [keyword words]), ...] in list order; blanks are dropped."""
    families: list[tuple[str, list[str]]] = []
    for chunk in text.split("|"):
        name, _, keywords = chunk.partition(":")
        name = name.strip()
        words = [_words(k).strip() for k in keywords.split(",") if k.strip()]
        if name and words:
            families.append((name, words))
    return families


def family_named_in(tag: str, families: list[tuple[str, list[str]]]) -> str | None:
    """The first family with a keyword that starts one of *tag*'s words (multi-word keywords match in order)."""
    words = _words(tag)
    for name, keywords in families:
        if any(f" {keyword}" in words for keyword in keywords):
            return name
    return None


def assign_families[K](
    tags_by_song: Mapping[K, set[str]],
    weight_by_song: Mapping[K, float],
    families: list[tuple[str, list[str]]],
) -> dict[str, str]:
    """Family per tag seen on these songs; tags with no keyword follow their songs' other tags."""
    if not families:
        return {tag: tag for tags in tags_by_song.values() for tag in tags}
    # Each distinct tag once: songs repeat the same few hundred tags (629 tags over 177k
    # song-tag pairs on the production library).
    distinct = dict.fromkeys(tag for tags in tags_by_song.values() for tag in tags)
    named = {tag: family_named_in(tag, families) for tag in distinct}
    votes: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for song, tags in tags_by_song.items():
        song_families = {named[t] for t in tags if named[t] is not None}
        for tag in tags:
            if named[tag] is None:
                for family in song_families:
                    votes[tag][family] += weight_by_song.get(song, 0.0)  # type: ignore[index]
    out: dict[str, str] = {}
    for tag, family in named.items():
        if family is not None:
            out[tag] = family
        elif votes.get(tag):
            out[tag] = max(sorted(votes[tag]), key=lambda f: votes[tag][f])
        else:
            out[tag] = tag
    return out
