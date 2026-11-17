"""Blind playlist comparison: the rules both playlists follow, and how votes are counted.

compared by ear. Both playlists come from the same seed and obey the same rules (seed left out, at most
``artist_cap`` songs per artist, ``length`` songs); only the similarity differs. Votes are counted per
experiment, and the result stays hidden until the number of votes fixed before the first vote is reached (or
the experiment is revealed early, which ends it).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from math import comb
from typing import TYPE_CHECKING, TypeVar

if TYPE_CHECKING:
    from collections.abc import Hashable, Iterable, Sequence

SongT = TypeVar("SongT", bound="Hashable")

SIDES = ("a", "b")
CHOICES = ("a", "b", "same", "skip")


def _norm(text: str) -> str:
    return " ".join(text.casefold().split())


def capped_playlist[SongT: "Hashable"](
    ranked: Iterable[tuple[SongT, str, str]],
    *,
    length: int,
    artist_cap: int,
    exclude: SongT,
    exclude_recording: tuple[str, str] | None = None,
) -> list[SongT]:
    """The first ``length`` songs of a best-first ranking, at most ``artist_cap`` per artist.

    ``ranked`` yields ``(song, artist, title)``. Skipped: ``exclude`` (the seed), the seed's
    own recording in other files (``exclude_recording`` = its ``(artist, title)``), and
    repeats of a recording already chosen (same artist and title, e.g. single and album
    versions). Songs with no artist are capped together under the empty name.
    """
    chosen: list[SongT] = []
    per_artist: Counter[str] = Counter()
    seen = {exclude}
    recordings: set[tuple[str, str]] = set()
    if exclude_recording is not None and exclude_recording[1].strip():
        recordings.add((_norm(exclude_recording[0]), _norm(exclude_recording[1])))
    for song, artist, title in ranked:
        if song in seen:
            continue
        seen.add(song)
        key = _norm(artist)
        recording = (key, _norm(title))
        if title.strip() and recording in recordings:
            continue
        if per_artist[key] >= artist_cap:
            continue
        recordings.add(recording)
        per_artist[key] += 1
        chosen.append(song)
        if len(chosen) == length:
            break
    return chosen


def sign_test_p(wins: int, losses: int) -> float | None:
    """Exact two-sided sign test: how surprising this split is if neither side is better.

    Ties are left out before calling. ``None`` when there are no decided votes.
    """
    n = wins + losses
    if n == 0:
        return None
    tail = sum(comb(n, k) for k in range(min(wins, losses) + 1)) / float(2**n)
    return float(min(1.0, 2 * tail))


@dataclass(frozen=True)
class Tally:
    """Votes translated from sides to methods."""

    sections: int
    whole_song: int
    same: int
    skipped: int
    p_value: float | None

    @property
    def decided(self) -> int:
        return self.sections + self.whole_song


def tally(votes: Sequence[tuple[str, str]]) -> Tally:
    """Count ``(vote, sections_side)`` pairs: which method each vote favoured."""
    sections = sum(1 for vote, side in votes if vote in SIDES and vote == side)
    whole = sum(1 for vote, side in votes if vote in SIDES and vote != side)
    same = sum(1 for vote, _ in votes if vote == "same")
    skipped = sum(1 for vote, _ in votes if vote == "skip")
    return Tally(sections, whole, same, skipped, sign_test_p(sections, whole))
