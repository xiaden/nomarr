"""Which songs carry which tags, as compact integer columns for set arithmetic."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from numpy.typing import NDArray

    from nomarr.helpers.dataclasses.song_tag_dataclass import TagRef


@dataclass(frozen=True, slots=True)
class TagIncidence:
    """Every assignment of a set of tags, one entry per (song, tag) pair.

    ``tags[j]`` is column ``j``. Assignment ``k`` puts song row ``song_index[k]``
    in column ``tag_index[k]``. Songs are numbered ``0 .. song_count - 1`` in no
    meaningful order; only songs carrying at least one of the tags are counted.
    Analytics over every song's moods touch about half a million assignments,
    which is too many to hand around as row objects.
    """

    tags: tuple[TagRef, ...]
    song_index: NDArray[np.int32]
    tag_index: NDArray[np.int32]
    song_count: int

    def matrix(self) -> NDArray[np.bool_]:
        """Songs x tags grid: ``True`` where the song carries the tag."""
        grid = np.zeros((self.song_count, len(self.tags)), dtype=np.bool_)
        grid[self.song_index, self.tag_index] = True
        return grid
