"""Library map (Explore): every song as a point on a flat map where songs that sound alike sit close together.

The layout itself is built and kept current by ``LibraryMapService``. This facade serves it: the points, the
colour of each point (by genre family or by one mood) and, for the few points someone points at, the song.

Colours follow what the rest of Nomarr already says: a song's genre family is the one the genre mixes put its
genre tags in (setting ``pp_genre_families``), and a song's mood strength is the strongest tier
(``nom:mood-strict`` over ``-regular`` over ``-loose``) it carries for that mood.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import numpy as np

from nomarr.components.ml.vectors.ml_library_map_comp import LAYOUT_ALGORITHMS
from nomarr.components.navidrome.genre_family_comp import assign_families, parse_families
from nomarr.helpers.constants.genre_families import DEFAULT_GENRE_FAMILIES
from nomarr.helpers.constants.library_map import (
    DEFAULT_LAYOUT_ALGORITHM,
    LIBRARY_MAP_DETAILS_MAX,
    MAP_MAX_FAMILY_CODES,
    MOOD_TIER_STRENGTH,
    MOODS_OFFERED,
    OTHER_FAMILY,
)
from nomarr.helpers.song_locator_codec import encode_song_locator

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from nomarr.helpers.dataclasses.library_map_dataclass import MapSnapshot
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.db import Database
    from nomarr.services.config_svc import ConfigService
    from nomarr.services.library_map_svc import LibraryMapService

_MOOD_NAMES = tuple(MOOD_TIER_STRENGTH)


class MapNotReadyError(RuntimeError):
    """The map cannot be drawn now: it is being built, could not be, or there is nothing to build it from."""


class MapRevisionError(RuntimeError):
    """The layout changed since the client drew it; it should load the points again."""


@dataclass(frozen=True, slots=True)
class MapPoints:
    """The points of a map: ``token`` names this exact set and order; ``x`` and ``y`` are unit-square floats."""

    token: str
    x: np.ndarray
    y: np.ndarray


@dataclass(frozen=True, slots=True)
class FamilyColours:
    """Genre family colouring: ``codes[i]`` indexes ``families`` (in list order, ``Other`` last), with song counts."""

    families: tuple[str, ...]
    counts: tuple[int, ...]
    codes: np.ndarray


@dataclass(frozen=True, slots=True)
class MoodColours:
    """Mood colouring: ``tiers[i]`` is 0 none, 1 loose, 2 regular, 3 strict for the chosen mood."""

    mood: str
    carriers: int
    tiers: np.ndarray


@dataclass(frozen=True, slots=True)
class MapSong:
    """What hovering a point shows, plus the locator that opens the song."""

    index: int
    file_id: str
    title: str
    artist: str
    album: str


@dataclass(frozen=True, slots=True)
class _ColourTable:
    token: str
    inputs: tuple[object, ...]  # what the table was read from; it is read again when any of it changes
    families: tuple[str, ...]
    family_counts: tuple[int, ...]
    family_codes: np.ndarray
    moods: tuple[str, ...]
    mood_counts: tuple[int, ...]
    mood_tiers: np.ndarray  # [moods, songs] uint8


def token_of(snapshot: MapSnapshot) -> str:
    """Name of a snapshot's exact points: the layout revision and how many there are."""
    return f"{snapshot.revision}-{len(snapshot.songs)}"


class LibraryMapFacade:
    """The library map for the web UI."""

    def __init__(
        self,
        db: Database,
        maps: LibraryMapService,
        config_service: ConfigService,
    ) -> None:
        self._db = db
        self._maps = maps
        self._config = config_service
        self._colours: dict[str, _ColourTable] = {}
        self._lock = threading.Lock()

    # ── state ───────────────────────────────────────────────────

    def status(self, backbone: str | None = None) -> dict[str, Any]:
        """The map's state for *backbone* (the similarity backbone unless named), starting any build it needs."""
        backbone = backbone or self._maps.default_backbone
        self._maps.ensure_fresh(backbone)
        state = self._maps.status(backbone)
        state["backbones"] = [b for b in self._db.ml.list_vector_collection_names() if self._has_vectors(b)]
        state["default_backbone"] = self._maps.default_backbone
        state["algorithms"] = sorted(LAYOUT_ALGORITHMS)
        state["default_algorithm"] = DEFAULT_LAYOUT_ALGORITHM
        return state

    def _has_vectors(self, backbone: str) -> bool:
        return self._db.ml.cold_vector_signature(backbone).count > 0

    def rebuild(self, backbone: str | None, algorithm: str, params: Mapping[str, float]) -> bool:
        """Build the map now; False if a build or placement is already running.

        Raises:
            ValueError: unknown algorithm, or a backbone with no stored vectors.

        """
        if algorithm not in LAYOUT_ALGORITHMS:
            msg = f"Unknown layout algorithm {algorithm!r}"
            raise ValueError(msg)
        if backbone is not None and (
            backbone not in self._db.ml.list_vector_collection_names() or not self._has_vectors(backbone)
        ):
            msg = f"No song has a {backbone!r} vector yet, so there is nothing to map"
            raise ValueError(msg)
        return self._maps.start_build(backbone, algorithm=algorithm, params=params)

    # ── points ──────────────────────────────────────────────────

    def _snapshot(self, backbone: str | None) -> MapSnapshot:
        backbone = backbone or self._maps.default_backbone
        self._maps.ensure_fresh(backbone)
        snapshot = self._maps.snapshot(backbone)
        if snapshot is None or not snapshot.songs:
            status = self._maps.status(backbone)["build"]
            if status["running"]:
                msg = "The library map is being built. It appears here when it is done."
            elif status["gave_up"]:
                msg = f"The library map could not be built ({status['error']}). Rebuild it from Advanced."
            else:
                msg = "There is no library map yet; it is built once enough songs have been analysed."
            raise MapNotReadyError(msg)
        return snapshot

    def points(self, backbone: str | None = None) -> MapPoints:
        """Every point of the map in a fixed order.

        Raises:
            MapNotReadyError: no map to draw yet.

        """
        snapshot = self._snapshot(backbone)
        return MapPoints(token=token_of(snapshot), x=snapshot.coordinates[:, 0], y=snapshot.coordinates[:, 1])

    # ── colours ─────────────────────────────────────────────────

    def moods(self, backbone: str | None = None) -> list[tuple[str, int]]:
        """The moods songs carry, with how many songs carry each, most common first."""
        table = self._table(self._snapshot(backbone), backbone)
        return list(zip(table.moods, table.mood_counts, strict=True))

    def genre_colours(self, backbone: str | None = None) -> tuple[str, FamilyColours]:
        """Each point's genre family: ``(token, colours)``."""
        snapshot = self._snapshot(backbone)
        table = self._table(snapshot, backbone)
        return table.token, FamilyColours(table.families, table.family_counts, table.family_codes)

    def mood_colours(self, mood: str, backbone: str | None = None) -> tuple[str, MoodColours]:
        """Each point's strongest tier for *mood*: ``(token, colours)``.

        Raises:
            ValueError: no song carries a mood by that name.

        """
        snapshot = self._snapshot(backbone)
        table = self._table(snapshot, backbone)
        if mood not in table.moods:
            msg = f"No song carries the mood {mood!r}"
            raise ValueError(msg)
        row = table.moods.index(mood)
        return table.token, MoodColours(mood, table.mood_counts[row], table.mood_tiers[row])

    def _table(self, snapshot: MapSnapshot, backbone: str | None) -> _ColourTable:
        key = backbone or self._maps.default_backbone
        token = token_of(snapshot)
        setting = str(self._config.get("pp_genre_families", DEFAULT_GENRE_FAMILIES))
        # The tables change only with the points, the tags or the family list: a cheap signature of the
        # tags decides, instead of re-reading every song's tags on a timer.
        inputs = (
            token,
            setting,
            self._db.library.tag_values_by_song_signature(("genre",)),
            self._db.library.tag_values_by_song_signature(_MOOD_NAMES),
        )
        with self._lock:
            held = self._colours.get(key)
            if held is not None and held.inputs == inputs:
                return held
            table = self._read_colours(snapshot, token, inputs, setting)
            self._colours[key] = table
            return table

    def _read_colours(
        self, snapshot: MapSnapshot, token: str, inputs: tuple[object, ...], setting: str
    ) -> _ColourTable:
        position = snapshot.position
        count = len(snapshot.songs)
        families = parse_families(setting)
        # One byte per song: the families the list names, then "other". A longer list keeps its first ones.
        names = [name for name, _ in families][: MAP_MAX_FAMILY_CODES - 1]
        genres = self._db.library.list_tag_values_by_song(("genre",))
        tags_by_song = {song: set(values["genre"]) for song, values in genres.items() if values.get("genre")}
        family_of = assign_families(tags_by_song, dict.fromkeys(tags_by_song, 1.0), families)
        code_of = {name: i for i, name in enumerate(names)}
        other = len(names)
        codes = np.full(count, other, dtype=np.uint8)
        for song in tags_by_song:
            at = position.get(song)
            if at is None:
                continue
            for tag in genres[song]["genre"]:  # in the order the file lists them
                code = code_of.get(family_of.get(tag, ""))
                if code is not None:
                    codes[at] = code
                    break
        tally = np.bincount(codes, minlength=other + 1)
        mood_values = self._db.library.list_tag_values_by_song(_MOOD_NAMES, namespace="nom")
        by_mood: dict[str, np.ndarray] = {}
        for song, values in mood_values.items():
            at = position.get(song)
            if at is None:
                continue
            for name, strength in MOOD_TIER_STRENGTH.items():
                for mood in values.get(name, ()):
                    row = by_mood.get(mood)
                    if row is None:
                        row = by_mood[mood] = np.zeros(count, dtype=np.uint8)
                    row[at] = max(row[at], strength)
        ranked = sorted(by_mood, key=lambda m: (-int(np.count_nonzero(by_mood[m])), m))[:MOODS_OFFERED]
        return _ColourTable(
            token=token,
            inputs=inputs,
            families=(*names, OTHER_FAMILY),
            family_counts=tuple(int(n) for n in tally),
            family_codes=codes,
            moods=tuple(ranked),
            mood_counts=tuple(int(np.count_nonzero(by_mood[m])) for m in ranked),
            mood_tiers=np.stack([by_mood[m] for m in ranked]) if ranked else np.zeros((0, count), dtype=np.uint8),
        )

    # ── songs ───────────────────────────────────────────────────

    def songs(self, token: str, indices: Sequence[int], backbone: str | None = None) -> list[MapSong]:
        """The songs at *indices* of the points drawn under *token*.

        Raises:
            MapRevisionError: the map changed since *token*.
            ValueError: too many indices, or one outside the map.

        """
        if len(indices) > LIBRARY_MAP_DETAILS_MAX:
            msg = f"At most {LIBRARY_MAP_DETAILS_MAX} points per request"
            raise ValueError(msg)
        snapshot = self._snapshot(backbone)
        if token_of(snapshot) != token:
            msg = "The library map changed; load it again"
            raise MapRevisionError(msg)
        if any(i < 0 or i >= len(snapshot.songs) for i in indices):
            msg = "Point index outside the map"
            raise ValueError(msg)
        wanted: list[SongIdentity] = [snapshot.songs[i] for i in indices]
        tags = self._db.library.list_song_tags_for_songs(wanted)
        out: list[MapSong] = []
        for index, song in zip(indices, wanted, strict=True):
            values: dict[str, str] = {}
            for assignment in tags.get(song, ()):
                if assignment.namespace == "default" and assignment.name in {"title", "artist", "album"}:
                    values.setdefault(assignment.name, str(assignment.value))
            out.append(
                MapSong(
                    index=index,
                    file_id=encode_song_locator(song),
                    title=values.get("title", song.normalized_path.rsplit("/", 1)[-1]),
                    artist=values.get("artist", ""),
                    album=values.get("album", ""),
                )
            )
        return out
