"""Head-to-head duels: the songs where whole-song and section similarity disagree most.

Two whole playlists are too hard to call by ear: both are good, and most of each is songs both methods would
pick anyway, which carry no signal. A duel asks about one disagreement at a time: among the top ``top`` songs
of one method's ranking, the one the other method ranks lowest is that method's pick; the listener hears the
seed and the two picks, blind.

Two kinds of pick, mixed at random: - ``outlier`` (:func:`pick_duel`): among a method's top ``top``, the song
the other method   ranks lowest. Often far from the seed: a messy, technical comparison. - ``top``
(:func:`pick_top_duel`): a method's highest-ranked song that is not in the other   method's top ``depth``.
Usually close to the seed for both: a preference comparison.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, TypeVar

if TYPE_CHECKING:
    from collections.abc import Callable, Hashable, Sequence

SongT = TypeVar("SongT", bound="Hashable")


@dataclass(frozen=True)
class DuelPick[SongT: "Hashable"]:
    """One method's pick and where each method ranks it (0 = best; ``None`` = beyond the depth)."""

    song: SongT
    rank_by_picker: int
    rank_by_other: int | None


def _clean[SongT: "Hashable"](
    ranked: Sequence[SongT], *, exclude: SongT, recording: Callable[[SongT], tuple[str, str]]
) -> list[SongT]:
    """The ranking without the seed, the seed's recording, or a recording seen before."""
    seen = {recording(exclude)}
    kept: list[SongT] = []
    for song in ranked:
        key = recording(song)
        if song == exclude or (key[1] and key in seen):
            continue
        seen.add(key)
        kept.append(song)
    return kept


def _pick[SongT: "Hashable"](
    mine: list[SongT], other_rank: dict[SongT, int], *, top: int, taken: set[SongT]
) -> DuelPick[SongT] | None:
    missing = len(other_rank) + 1  # beyond the other ranking's depth: the largest disagreement
    best: DuelPick[SongT] | None = None
    best_gap = -1
    for rank, song in enumerate(mine[:top]):
        if song in taken:
            continue
        other = other_rank.get(song)
        gap = (missing if other is None else other) - rank
        if gap > best_gap:  # ties keep the better-ranked song
            best, best_gap = DuelPick(song, rank, other), gap
    return best


def pick_top_duel[SongT: "Hashable"](
    sections: Sequence[SongT],
    whole: Sequence[SongT],
    *,
    exclude: SongT,
    recording: Callable[[SongT], tuple[str, str]],
    depth: int,
) -> tuple[DuelPick[SongT], DuelPick[SongT]] | None:
    """``(sections' pick, whole-song's pick)``: each method's best song outside the other's top ``depth``.

    The seed, the seed's recording and repeats are left out, and the picks are different
    recordings. ``None`` when either method has no such song.
    """
    sections_clean = _clean(sections, exclude=exclude, recording=recording)
    whole_clean = _clean(whole, exclude=exclude, recording=recording)
    sections_rank = {s: i for i, s in enumerate(sections_clean)}
    whole_rank = {s: i for i, s in enumerate(whole_clean)}

    def best(mine: list[SongT], other_rank: dict[SongT, int], taken: set[tuple[str, str]]) -> DuelPick[SongT] | None:
        for rank, song in enumerate(mine):
            other = other_rank.get(song)
            if (other is None or other >= depth) and recording(song) not in taken:
                return DuelPick(song, rank, other)
        return None

    by_sections = best(sections_clean, whole_rank, set())
    if by_sections is None:
        return None
    by_whole = best(whole_clean, sections_rank, {recording(by_sections.song)})
    if by_whole is None:
        return None
    return by_sections, by_whole


def pick_duel[SongT: "Hashable"](
    sections: Sequence[SongT],
    whole: Sequence[SongT],
    *,
    exclude: SongT,
    recording: Callable[[SongT], tuple[str, str]],
    top: int,
) -> tuple[DuelPick[SongT], DuelPick[SongT]] | None:
    """``(sections' pick, whole-song's pick)``, or ``None`` when the rankings cannot disagree.

    Both rankings are best first. ``recording`` gives a song's normalised ``(artist, title)``;
    the seed, the seed's recording and repeats are left out. Each pick is, among its method's
    top ``top`` songs, the one the other method ranks lowest. The two picks are different
    recordings.
    """
    sections_clean = _clean(sections, exclude=exclude, recording=recording)
    whole_clean = _clean(whole, exclude=exclude, recording=recording)
    sections_rank = {s: i for i, s in enumerate(sections_clean)}
    whole_rank = {s: i for i, s in enumerate(whole_clean)}
    by_sections = _pick(sections_clean, whole_rank, top=top, taken=set())
    if by_sections is None:
        return None
    taken = {s for s in whole_clean if recording(s) == recording(by_sections.song)}
    by_whole = _pick(whole_clean, sections_rank, top=top, taken=taken)
    if by_whole is None:
        return None
    return by_sections, by_whole
