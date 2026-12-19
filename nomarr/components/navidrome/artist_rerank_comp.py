"""One artist rule for every playlist and mix: re-rank so one artist's songs spread out.

Rank-based re-ranking replaces a cap on songs per artist in every playlist type: an artist's further songs
move down the list instead of being dropped, so they still come in once the other artists are used up. The
step is adjustable in Settings.

Items arrive best first; an item's rank is its position in that order. Each song already taken
from an artist pushes that artist's next song back by ``step`` places: its effective position is
``rank + step * taken``. Songs are taken by lowest effective position (ties: better rank first).
A strong artist still shows up several times, spaced out; nothing is ever dropped, so a pool of
one artist still fills to ``limit``. Items whose artist is unknown (empty key) are never pushed
back.
"""

from __future__ import annotations

import heapq
from collections import deque
from typing import TYPE_CHECKING, TypeVar

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

DEFAULT_ARTIST_REPEAT_STEP = 0.18
"""Places per song already taken, as a share of the playlist length (9 places in a 50-song list)."""

T = TypeVar("T")


def artist_repeat_step(length: int, share: float = DEFAULT_ARTIST_REPEAT_STEP) -> int:
    """The push-back in places for a list of ``length`` songs; ``share <= 0`` turns it off."""
    if share <= 0 or length <= 0:
        return 0
    return max(1, round(share * length))


def rerank_by_artist[T](
    items: Iterable[T],
    artist_of: Callable[[T], str],
    limit: int,
    step: int,
) -> list[T]:
    """Up to ``limit`` of the ranked ``items``, re-ranked so each artist's songs spread out.

    ``items`` may be lazy: it is read only as far as the choice needs (an unread item can never
    beat an artist's next song whose effective position is at or before the next unread rank).
    """
    if limit <= 0:
        return []
    source = iter(items)
    next_rank = 0
    exhausted = False
    taken: dict[str, int] = {}
    waiting: dict[str, deque[tuple[int, T]]] = {}
    # One entry per artist with songs waiting: (effective position, rank, artist key).
    heads: list[tuple[int, int, str]] = []
    out: list[T] = []

    def push_head(artist: str) -> None:
        rank, _ = waiting[artist][0]
        heapq.heappush(heads, (rank + step * taken.get(artist, 0), rank, artist))

    while len(out) < limit:
        if not exhausted and (not heads or heads[0][0] > next_rank):
            try:
                item = next(source)
            except StopIteration:
                exhausted = True
                continue
            rank = next_rank
            next_rank += 1
            artist = artist_of(item) or f"\0unknown:{rank}"  # an unknown artist is never pushed back
            queue = waiting.setdefault(artist, deque())
            queue.append((rank, item))
            if len(queue) == 1:
                push_head(artist)
            continue
        if not heads:
            break
        _, _, artist = heapq.heappop(heads)
        _, picked = waiting[artist].popleft()
        out.append(picked)
        taken[artist] = taken.get(artist, 0) + 1
        if waiting[artist]:
            push_head(artist)
    return out
