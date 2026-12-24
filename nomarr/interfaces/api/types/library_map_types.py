"""Library map API models (web UI)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from nomarr.helpers.constants.library_map import DEFAULT_LAYOUT_ALGORITHM, LIBRARY_MAP_DETAILS_MAX


class LibraryMapBuildState(BaseModel):
    """The background build or placement, if one runs or just failed."""

    running: bool
    backbone: str | None = None
    kind: str = Field("", description="'build' or 'place'")
    phase: str = Field("", description="reading, fitting, writing or placing")
    done: int = 0
    total: int = Field(0, description="0 while the total is not known yet")
    error: str | None = Field(None, description="Why the last build failed")
    gave_up: bool = Field(
        False, description="Automatic builds stopped after repeated failures; Build starts them again"
    )


class LibraryMapStatus(BaseModel):
    """Whether a map exists for a backbone, how current it is, and the state of its build."""

    backbone: str
    ready: bool
    algorithm: str | None = None
    params: dict[str, float] = Field(default_factory=dict)
    songs: int | None = Field(None, description="Points on the map")
    waiting: int | None = Field(None, description="Analysed songs not on the map yet; they are placed by themselves")
    built_count: int | None = Field(None, description="Songs the layout was fitted on")
    placed: int | None = Field(None, description="Songs placed on it since it was fitted")
    changed: int | None = Field(None, description="Songs placed, waiting or removed since it was fitted")
    rebuild_at: float | None = Field(None, description="Changed songs at which it rebuilds by itself")
    built_at_ms: int | None = None
    build: LibraryMapBuildState
    backbones: list[str] = Field(description="Backbones with analysed songs, which a map can be built for")
    default_backbone: str
    algorithms: list[str]
    default_algorithm: str = DEFAULT_LAYOUT_ALGORITHM


class LibraryMapBuildRequest(BaseModel):
    """Build the map now."""

    backbone: str | None = Field(None, description="Defaults to the backbone the similarity features use")
    algorithm: str = DEFAULT_LAYOUT_ALGORITHM
    edge_clip: float | None = Field(
        None, ge=0.0, le=0.2, description="Share of songs at each end of each axis pulled to the edge"
    )


class LibraryMapBuildStarted(BaseModel):
    """Whether a build started (false: one is already running)."""

    started: bool


class LibraryMapPoints(BaseModel):
    """Every point: x and y as base64 little-endian uint16 over the unit square, in one fixed song order."""

    token: str = Field(description="Names this exact set of points; send it back when asking about points")
    count: int
    x: str
    y: str


class LibraryMapSpace(BaseModel):
    """Every point's place in 3-D: base64 little-endian uint16 over the unit cube, in the order of the flat points."""

    token: str = Field(description="The same token as the flat points when both show the same map")
    count: int
    x: str
    y: str
    z: str


class LibraryMapFamily(BaseModel):
    """One genre family of the legend."""

    name: str
    count: int


class LibraryMapGenreColours(BaseModel):
    """Genre family of every point: base64 uint8 codes indexing ``families``."""

    token: str
    families: list[LibraryMapFamily]
    codes: str


class LibraryMapMoodColours(BaseModel):
    """Strongest tier of one mood for every point: base64 uint8, 0 none, 1 loose, 2 regular, 3 strict."""

    token: str
    mood: str
    carriers: int
    tiers: str


class LibraryMapMood(BaseModel):
    """A mood some songs carry."""

    name: str
    count: int


class LibraryMapMoods(BaseModel):
    """Moods that can colour the map, most common first."""

    moods: list[LibraryMapMood]


class LibraryMapStrongestMood(BaseModel):
    """Strongest mood of every point: base64 uint8 codes indexing ``moods``, 255 for a song with no mood score."""

    token: str
    moods: list[LibraryMapMood] = Field(description="In a fixed order, with how many songs each one is strongest in")
    codes: str
    strength: str = Field(description="Base64 uint8: 0 the least pronounced song of the library, 255 the most")


class LibraryMapSongsRequest(BaseModel):
    """Which points to name."""

    token: str
    indices: list[int] = Field(max_length=LIBRARY_MAP_DETAILS_MAX)
    backbone: str | None = None


class LibraryMapSong(BaseModel):
    """One point's song."""

    index: int
    file_id: str = Field(description="Opaque SongLocator token")
    title: str
    artist: str
    album: str


class LibraryMapSongs(BaseModel):
    """The songs at the asked points."""

    songs: list[LibraryMapSong]
