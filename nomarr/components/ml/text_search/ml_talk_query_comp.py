"""Whether a typed description asks for talk (skits, voicemails, spoken word), read from its words."""

from __future__ import annotations

import re

from nomarr.helpers.constants.text_search import TALK_QUERY_WORDS

_TALK_WORDS = re.compile(r"\b(?:" + "|".join(TALK_QUERY_WORDS) + r")\b", re.IGNORECASE)


def asks_for_talk(query: str) -> bool:
    """Whether *query* contains a word that asks for talk (case-insensitive, whole words only).

    The words decide, never a similarity score: a joke can score as close to talk as a request for it does.
    """
    return _TALK_WORDS.search(query) is not None
