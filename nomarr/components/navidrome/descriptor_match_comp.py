"""Resolve portable track descriptors against Nomarr library metadata.

Descriptors are built from F's ID-free typed carriers (``TaggedSong``) and a
UUID-bearing ``SongIdentity`` locator. The ``nomarr_file_key`` field is the opaque
``nom1`` SongLocator token — never a generated ``songs.id``/``file_id``.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, TypedDict

from nomarr.components.library.library_song_query_comp import (
    locators_for_carriers,
    tagged_songs_for_locators,
    tagged_songs_with_locators,
)
from nomarr.components.library.song_query_types import TaggedSong, TrackSong
from nomarr.components.playlist_import.metadata_normalizer_comp import normalize_artist, normalize_title
from nomarr.helpers.constants.navidrome_limits import DESCRIPTOR_DURATION_TOLERANCE_MS
from nomarr.helpers.dataclasses.song_tag_dataclass import TagRef
from nomarr.helpers.song_locator_codec import decode_song_locator, encode_song_locator

if TYPE_CHECKING:
    from collections.abc import Sequence

    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.helpers.dataclasses.song_dataclass import Song
    from nomarr.helpers.dto.library_dto import FileTag
    from nomarr.persistence.db import Database


class TrackDescriptor(TypedDict):
    """Portable track descriptor exchanged between plugin and Nomarr."""

    title: str
    artist: str
    album: str
    album_artist: str
    duration_ms: int | None
    track_number: int | None
    disc_number: int | None
    year: int | None
    nomarr_file_key: str | None


def same_song_key(title: str, artist: str) -> tuple[str, str] | None:
    """Library copies of one song share this key (normalized title + artist); ``None`` when either is blank."""
    return (normalize_title(title), normalize_artist(artist)) if title and artist else None


def artist_key(artist: str) -> str:
    """Normalized artist for the per-artist cap; empty when the artist is blank."""
    return normalize_artist(artist) if artist else ""


def _tag_map(tags: Sequence[FileTag]) -> dict[str, str]:
    return {tag.key.casefold(): tag.value for tag in tags}


_LEADING_INT = re.compile(r"\d+")


def _int_from(value: object) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    # The leading number: "2/10" is track 2, "2003-05-01" is year 2003.
    match = _LEADING_INT.match(str(value).strip())
    return int(match.group()) if match else None


def _duration_ms(duration_seconds: object) -> int | None:
    if isinstance(duration_seconds, (int, float)) and not isinstance(duration_seconds, bool):
        return int(float(duration_seconds) * 1000.0)
    return None


def _duration_close(
    lhs_ms: int | None, rhs_ms: int | None, tolerance_ms: int = DESCRIPTOR_DURATION_TOLERANCE_MS
) -> bool:
    if lhs_ms is None or rhs_ms is None:
        return False
    return abs(lhs_ms - rhs_ms) <= tolerance_ms


def _normalize_title(value: str) -> str:
    return normalize_title(value) if value else ""


def _descriptor_from_carrier(carrier: TaggedSong, locator: SongIdentity) -> TrackDescriptor:
    """Project an ID-free typed carrier + locator into a portable descriptor."""
    tags = _tag_map(carrier.tags)
    metadata = carrier.metadata

    def meta_str(key: str) -> str:
        value = metadata.get(key)
        return str(value) if value is not None else ""

    return TrackDescriptor(
        title=tags.get("title") or meta_str("title"),
        artist=tags.get("artist") or meta_str("artist"),
        album=tags.get("album") or meta_str("album"),
        album_artist=meta_str("album_artist") or tags.get("album_artist") or meta_str("artist"),
        duration_ms=_duration_ms(carrier.song.duration_seconds),
        track_number=_int_from(tags.get("track_number") or tags.get("tracknumber")),
        disc_number=_int_from(tags.get("disc_number") or tags.get("discnumber")),
        year=_int_from(tags.get("year") or metadata.get("year")),
        nomarr_file_key=encode_song_locator(locator),
    )


def build_track_descriptor(carrier: TaggedSong, locator: SongIdentity) -> TrackDescriptor:
    """Build a portable descriptor from an ID-free typed carrier and its locator."""
    return _descriptor_from_carrier(carrier, locator)


def _candidate_songs(db: Database, seeds: Sequence[TrackDescriptor]) -> list[list[Song]]:
    """Candidate songs per seed: same title ignoring case, else (no title) the exact artist tag.

    Titles are looked up in one query; a title the batch misses falls back to
    the single ILIKE search, so case folding Postgres and Python disagree on
    still resolves.
    """
    titled = {seed["title"].lower() for seed in seeds if seed.get("title", "")}
    by_title = db.library.find_songs_with_tag_values_ci("title", titled) if titled else {}
    out: list[list[Song]] = []
    for seed in seeds:
        title = seed.get("title", "")
        if title:
            songs = by_title.get(title.lower())
            if songs is None:
                songs = db.library.find_songs_with_tag_pattern("title", title, limit=None)
        elif seed.get("artist", ""):
            songs = db.library.find_songs_with_tag(TagRef(name="artist", value=seed["artist"]), limit=None)
        else:
            songs = ()
        out.append(list(songs))
    return out


def _candidate_locators(db: Database, seeds: Sequence[TrackDescriptor]) -> list[list[SongIdentity]]:
    """Locate candidate songs per seed, resolving all their locators in one pass."""
    per_seed = _candidate_songs(db, seeds)
    unique: dict[tuple[str, str], Song] = {}
    for songs in per_seed:
        for song in songs:
            unique.setdefault((song.path, song.normalized_path), song)
    keys = list(unique)
    carriers = [TrackSong(song=unique[key], metadata={}, isrc=None) for key in keys]
    locator_of = dict(zip(keys, locators_for_carriers(db, carriers), strict=True))
    out: list[list[SongIdentity]] = []
    for songs in per_seed:
        seen: set[SongIdentity] = set()
        located: list[SongIdentity] = []
        for song in songs:
            locator = locator_of[(song.path, song.normalized_path)]
            if locator is not None and locator not in seen:
                seen.add(locator)
                located.append(locator)
        out.append(located)
    return out


def _carrier_for_locator(db: Database, locator: SongIdentity) -> TaggedSong | None:
    """Build an ID-free typed carrier for one locator via the authoritative facade."""
    carriers = tagged_songs_for_locators(db, [locator])
    return carriers[0] if carriers else None


def descriptor_for_locator(db: Database, locator: SongIdentity) -> TrackDescriptor | None:
    """Build a portable descriptor for one locator, or ``None`` when absent."""
    carrier = _carrier_for_locator(db, locator)
    if carrier is None:
        return None
    return _descriptor_from_carrier(carrier, locator)


def descriptors_for_locators(db: Database, locators: Sequence[SongIdentity]) -> dict[SongIdentity, TrackDescriptor]:
    """Portable descriptors for many locators in one read; a locator that no longer names a song is left out."""
    return {
        locator: _descriptor_from_carrier(carrier, locator)
        for locator, carrier in tagged_songs_with_locators(db, locators)
    }


def _descriptors_by_key(db: Database, locators: Sequence[SongIdentity]) -> dict[str, TrackDescriptor]:
    """Build descriptors keyed by the opaque locator token for each candidate, in one read."""
    return {
        encode_song_locator(locator): _descriptor_from_carrier(carrier, locator)
        for locator, carrier in tagged_songs_with_locators(db, locators)
    }


def _pick_copy(keys: list[str], descriptors_by_key: dict[str, TrackDescriptor], seed: TrackDescriptor) -> str:
    """Pick one of several library copies that match a seed at the same step.

    Copies matching at one step are the same song (duplicate files or
    editions), so any of them answers "tracks like this". The pick is
    deterministic: closest duration first, then the lowest library path.
    """
    seed_ms = seed.get("duration_ms")

    def distance(key: str) -> tuple[float, str, str]:
        copy_ms = descriptors_by_key[key].get("duration_ms")
        gap = float("inf") if seed_ms is None or copy_ms is None else float(abs(copy_ms - seed_ms))
        return (gap, decode_song_locator(key).path, key)

    return min(keys, key=distance)


def resolve_seed_descriptor_to_file(db: Database, seed: TrackDescriptor) -> tuple[str | None, str]:
    """Resolve a portable seed descriptor to one opaque Nomarr locator token.

    When several library copies match at the same step, one is picked by
    ``_pick_copy`` instead of failing the request.
    """
    return resolve_seed_descriptors_to_files(db, [seed])[0]


def resolve_seed_descriptors_to_files(db: Database, seeds: Sequence[TrackDescriptor]) -> list[tuple[str | None, str]]:
    """``resolve_seed_descriptor_to_file`` for many seeds, in input order, reading the library in a few batches."""
    candidates = _candidate_locators(db, seeds)
    all_locators = list(dict.fromkeys(locator for located in candidates for locator in located))
    descriptors = _descriptors_by_key(db, all_locators)
    results: list[tuple[str | None, str]] = []
    for seed, located in zip(seeds, candidates, strict=True):
        keys = [encode_song_locator(locator) for locator in located]
        seed_descriptors = {key: descriptors[key] for key in keys if key in descriptors}
        results.append(_match_seed(seed, seed_descriptors) if seed_descriptors else (None, "descriptor_unresolved"))
    return results


def _match_seed(seed: TrackDescriptor, descriptors_by_key: dict[str, TrackDescriptor]) -> tuple[str | None, str]:
    """Pick the candidate matching *seed* at the earliest step (album + duration, track position, duration, name)."""
    title = _normalize_title(seed.get("title", ""))
    artist = normalize_artist(seed.get("artist", "")) if seed.get("artist") else ""
    album = _normalize_title(seed.get("album", ""))
    album_artist = normalize_artist(seed.get("album_artist", "")) if seed.get("album_artist") else ""

    step2_matches = [
        key
        for key, descriptor in descriptors_by_key.items()
        if _normalize_title(descriptor["title"]) == title
        and normalize_artist(descriptor["artist"]) == artist
        and _normalize_title(descriptor["album"]) == album
        and _duration_close(descriptor.get("duration_ms"), seed.get("duration_ms"))
    ]
    if step2_matches:
        return _pick_copy(step2_matches, descriptors_by_key, seed), ""

    step3_matches = [
        key
        for key, descriptor in descriptors_by_key.items()
        if _normalize_title(descriptor["title"]) == title
        and _normalize_title(descriptor["album"]) == album
        and normalize_artist(descriptor.get("album_artist", "")) == album_artist
        and descriptor.get("track_number") == seed.get("track_number")
        and descriptor.get("disc_number") == seed.get("disc_number")
    ]
    if step3_matches:
        return _pick_copy(step3_matches, descriptors_by_key, seed), ""

    step4_matches = [
        key
        for key, descriptor in descriptors_by_key.items()
        if _normalize_title(descriptor["title"]) == title
        and normalize_artist(descriptor["artist"]) == artist
        and _duration_close(descriptor.get("duration_ms"), seed.get("duration_ms"))
    ]
    if step4_matches:
        return _pick_copy(step4_matches, descriptors_by_key, seed), ""

    fallback_matches = [
        key
        for key, descriptor in descriptors_by_key.items()
        if _normalize_title(descriptor["title"]) == title and normalize_artist(descriptor["artist"]) == artist
    ]
    if fallback_matches:
        return _pick_copy(fallback_matches, descriptors_by_key, seed), ""
    return None, "descriptor_unresolved"
