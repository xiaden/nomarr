"""Song path: a playlist that walks from a start song to an end song through the sound space.

Each step between the two has a target: the spherical interpolation of the start and end embeddings at that
step's fraction of the way. The nearest songs to each target (the vector index) are that step's candidates.
The first pick takes the nearest free candidate at every step. Smoothing rounds then revisit each step and
rank its candidates by how close their two hops (to the song before and the song after) come to the path's
average hop, plus a weighted distance from the step's target, so consecutive steps are about equally far
apart. The shared artist rule (``pick_spread``) decides among the ranked candidates, and no song or library
copy of a song is used twice.

The search is a callable, so this module holds no database access: the workflow gives it the vector index.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from nomarr.components.ml.vectors.ml_vector_math_comp import OppositeVectorsError, slerp
from nomarr.components.navidrome.artist_rerank_comp import pick_spread
from nomarr.helpers.constants.song_mix import (
    SONG_PATH_CANDIDATES,
    SONG_PATH_LOOKUP_STRIDE,
    SONG_PATH_SMOOTHING_PASSES,
    SONG_PATH_TARGET_WEIGHT,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity

#: Not enough free songs near a step's target even after widening the search.
_WIDEN = 5


class SongPathError(ValueError):
    """No path could be built: the library has too few distinct songs near the way."""


@dataclass(frozen=True)
class PathSong:
    """A song the path can use: its unit vector, its artist key and its same-song key."""

    song: SongIdentity
    vector: np.ndarray
    artist: str
    copy_key: tuple[str, str] | None


#: ``search_many(queries, k)``: for each unit query vector, the *k* nearest songs, nearest first.
type SearchMany = Callable[[Sequence[np.ndarray], int], list[list[PathSong]]]


def _pick(pool: Sequence[PathSong], others: Sequence[PathSong], step: int) -> PathSong | None:
    """The pool's best song not already among *others* (by song or by library copy), artist rule applied."""
    songs = {o.song for o in others}
    copies = {o.copy_key for o in others if o.copy_key is not None}
    taken = Counter(o.artist for o in others if o.artist)
    free = [c for c in pool if c.song not in songs and (c.copy_key is None or c.copy_key not in copies)]
    return pick_spread(free, lambda c: c.artist, taken, step)


def build_song_path(
    start: PathSong,
    end: PathSong,
    length: int,
    search_many: SearchMany,
    *,
    artist_step: int,
    candidates: int = SONG_PATH_CANDIDATES,
    lookup_stride: int = SONG_PATH_LOOKUP_STRIDE,
    passes: int = SONG_PATH_SMOOTHING_PASSES,
    target_weight: float = SONG_PATH_TARGET_WEIGHT,
) -> list[PathSong]:
    """*length* songs from *start* to *end*, each step near its interpolated target, no song or copy twice.

    Raises:
        SongPathError: the start and end are opposite in the sound space, or a step has no free song among
            its *candidates* nearest (even widened).

    """
    try:
        targets = [slerp(start.vector, end.vector, i / (length - 1)) for i in range(1, length - 1)]
    except OppositeVectorsError:
        msg = "The two songs lie in opposite directions of the sound space; no path runs between them."
        raise SongPathError(msg) from None
    path = [start, *[start] * len(targets), end]
    pools = _candidate_pools(targets, search_many, candidates, lookup_stride)
    for i, pool in enumerate(pools, start=1):
        pick = _pick(pool, [*path[:i], end], artist_step)
        if pick is None:
            pools[i - 1] = search_many([targets[i - 1]], candidates * _WIDEN)[0]
            pick = _pick(pools[i - 1], [*path[:i], end], artist_step)
        if pick is None:
            msg = "Not enough different songs near the way between the two songs to fill the path."
            raise SongPathError(msg)
        path[i] = pick
    for _ in range(passes):
        before, spread = list(path), step_distance_spread(path)
        _even_out(path, targets, pools, artist_step, target_weight)
        if step_distance_spread(path) >= spread:  # a round that did not even the hops out is not kept
            path[:] = before
            break
    return path


def _candidate_pools(
    targets: Sequence[np.ndarray], search_many: SearchMany, candidates: int, stride: int
) -> list[list[PathSong]]:
    """Each target's candidates: the index is asked about every *stride*-th target, and a step in between takes
    the songs found for the two asked targets around it, nearest to its own target first."""
    asked = list(range(0, len(targets), max(1, stride)))
    if asked[-1] != len(targets) - 1:
        asked.append(len(targets) - 1)
    found = search_many([targets[i] for i in asked], candidates)
    pools: list[list[PathSong]] = []
    after = 0
    for i, target in enumerate(targets):
        while asked[after] < i:
            after += 1
        before = after if asked[after] == i else after - 1
        union = {song.song: song for song in [*found[before], *found[after]]}
        ranked = sorted(union.values(), key=lambda song: -float(song.vector @ target))
        pools.append(ranked[:candidates])
    return pools


def _even_out(
    path: list[PathSong],
    targets: Sequence[np.ndarray],
    pools: Sequence[Sequence[PathSong]],
    artist_step: int,
    target_weight: float,
) -> None:
    """One smoothing round in place: each step takes the candidate whose hops are closest to the average hop."""
    mean_hop = float(np.mean(1.0 - np.array(step_similarities(path)[1:])))
    if mean_hop <= 0:
        return
    for i in range(1, len(path) - 1):
        before, after, target = path[i - 1].vector, path[i + 1].vector, targets[i - 1]

        def cost(
            candidate: PathSong, before: np.ndarray = before, after: np.ndarray = after, target: np.ndarray = target
        ) -> float:
            hops = (1.0 - float(candidate.vector @ before) - mean_hop) ** 2 + (
                1.0 - float(candidate.vector @ after) - mean_hop
            ) ** 2
            return hops / mean_hop**2 + target_weight * (1.0 - float(candidate.vector @ target)) / mean_hop

        pick = _pick(sorted(pools[i - 1], key=cost), path[:i] + path[i + 1 :], artist_step)
        if pick is not None:
            path[i] = pick


def step_similarities(path: Sequence[PathSong]) -> list[float]:
    """Cosine similarity of each song to the one before it (the first song: 1.0)."""
    return [1.0] + [float(np.clip(path[i].vector @ path[i - 1].vector, -1.0, 1.0)) for i in range(1, len(path))]


def step_distance_spread(path: Sequence[PathSong]) -> float:
    """Evenness of a path: standard deviation over mean of its consecutive cosine distances (0 is perfectly even)."""
    distances = 1.0 - np.array(step_similarities(path)[1:])
    mean = float(distances.mean())
    return float(distances.std() / mean) if mean > 0 else 0.0
