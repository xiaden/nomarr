"""Values of the library map: the stored layout of one backbone and the points placed in it."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np

    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity


@dataclass(frozen=True, slots=True)
class MapPlaces:
    """Where songs sit in both drawings of a map, one row per song (float32).

    The two are drawn apart from the same neighbours: ``space`` is not ``plane`` with a height added.
    """

    plane: np.ndarray  # [songs, 2]: the flat map
    space: np.ndarray  # [songs, 3]: the map that can be turned


@dataclass(frozen=True, slots=True)
class LayoutRecord:
    """What is stored about one backbone's layout, besides the points.

    The algorithm's basis for placing new songs is stored with it but read separately (it is megabytes, and most
    readers only ask how current the layout is).
    ``origin_x``, ``origin_y`` and ``scale`` map the algorithm's raw flat coordinates onto the unit square, and
    ``space_origin`` and ``space_scale`` its raw 3-D ones onto the unit cube;
    ``built_count`` the songs it was fitted on, ``placed_count`` the songs placed on it since,
    and ``vector_signature`` the cold vectors' count and newest write time when it was fitted.
    ``revision`` changes whenever the set or position of points changes.
    """

    backbone: str
    algorithm: str
    params: dict[str, float]
    origin_x: float
    origin_y: float
    scale: float
    space_origin: tuple[float, float, float]
    space_scale: float
    built_count: int
    placed_count: int
    vector_count: int
    vector_updated_ms: int
    built_at_ms: int
    revision: int


@dataclass(frozen=True, slots=True)
class LayoutPoints:
    """Every point of one layout: row ``i`` of ``places`` (unit square, unit cube) is ``songs[i]``'s."""

    songs: tuple[SongIdentity, ...]
    places: MapPlaces
    revision: int


@dataclass(frozen=True, slots=True)
class PendingVectors:
    """Songs that have a cold vector but no point yet, with their vectors (float32 [songs, dims])."""

    songs: tuple[SongIdentity, ...]
    vectors: np.ndarray


@dataclass(frozen=True, slots=True)
class LayoutCounts:
    """How the stored points relate to the backbone's cold vectors: songs placed, missing a point."""

    points: int
    without_point: int


@dataclass(frozen=True, slots=True)
class MapSnapshot:
    """The layout as the server serves it: points in a fixed order plus the revision they belong to."""

    revision: int
    songs: tuple[SongIdentity, ...]
    places: MapPlaces
    position: dict[SongIdentity, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.position:
            self.position.update({song: i for i, song in enumerate(self.songs)})
