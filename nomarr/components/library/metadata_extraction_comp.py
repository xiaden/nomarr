"""Metadata extraction component for audio files.

Handles format-specific tag extraction for MP4/M4A, FLAC, MP3, and other audio formats.
Uses mutagen library for low-level tag access.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
from typing import TYPE_CHECKING, Any

import mutagen
from mutagen.flac import FLAC
from mutagen.id3 import ID3, ID3NoHeaderError
from mutagen.mp4 import MP4
from mutagen.oggopus import OggOpus
from mutagen.oggvorbis import OggVorbis

from nomarr.components.conversion.conversion_note_comp import read_conversion_note
from nomarr.components.library.musicbrainz_ids_comp import read_musicbrainz_ids
from nomarr.components.ml.audio.ml_audio_comp import AudioLoadCrashError, load_audio_mono
from nomarr.components.ml.audio.ml_chromaprint_comp import compute_chromaprint
from nomarr.components.tagging.tag_normalization_comp import (
    normalize_id3_tags,
    normalize_mp4_tags,
    normalize_vorbis_tags,
)
from nomarr.helpers.constants.song_year import MIN_REAL_YEAR, YEAR_TAG_SOURCES

logger = logging.getLogger(__name__)
if TYPE_CHECKING:
    from nomarr.helpers.dto.path_dto import LibraryPath


def _parse_single_value(value: str | None) -> str | None:
    """Parse a tag value that may be a JSON array, returning the first element.

    Args:
        value: Raw tag value (may be JSON array string or plain string)

    Returns:
        First element as string if JSON array, otherwise the value itself

    """
    if not value:
        return None
    if value.startswith("[") and value.endswith("]"):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, list) and parsed:
                return str(parsed[0])
        except json.JSONDecodeError:
            pass  # Not valid JSON; fall through to return value as-is
    return value


def _parse_multi_values(value: str | None) -> list[str]:
    """Parse a tag value into a list of individual values.

    Handles:
    - JSON array strings: '["Pop; Rock"]' or '["Pop", "Rock"]'
    - Semicolon-delimited strings: "Pop; Rock; Electronic"
    - Single values: "Pop"
    - None/empty: returns []

    Each element is further split on semicolons to handle the common case
    where taggers store multiple values as "Value1; Value2; Value3" in a
    single tag field.

    Args:
        value: Raw tag value (may be JSON array string, semicolon-delimited, or plain string)

    Returns:
        List of individual values, stripped of whitespace

    """
    if not value:
        return []

    # Try to parse as JSON array first
    raw_values: list[str] = []
    if value.startswith("[") and value.endswith("]"):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, list):
                raw_values = [str(v) for v in parsed if v]
            else:
                raw_values = [value]
        except json.JSONDecodeError:
            raw_values = [value]
    else:
        raw_values = [value]

    # Split each value by semicolons and flatten
    genres: list[str] = []
    for v in raw_values:
        for part in v.split(";"):
            stripped = part.strip()
            if stripped:
                genres.append(stripped)

    return genres


def _parse_tag_value(value: str | None) -> str | list[str] | None:
    """Parse a tag value that may be a JSON array or plain string.

    Args:
        value: Raw tag value (may be JSON array string or plain string)

    Returns:
        - None if value is empty/None
        - list[str] if value is a JSON array
        - str if value is a plain string

    """
    if not value:
        return None
    if value.startswith("[") and value.endswith("]"):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, list):
                return [str(v) for v in parsed if v]
        except json.JSONDecodeError:
            pass  # Not valid JSON; fall through to return value as plain string
    return value


def _extract_artist_string(artist_raw: str | list[str] | None) -> str | None:
    """Extract single artist string from raw value."""
    if isinstance(artist_raw, list):
        return artist_raw[0] if artist_raw else None
    return artist_raw


def _build_artists_list(artists_raw: str | list[str] | None) -> list[str]:
    """Build and deduplicate artists list from raw value."""
    if isinstance(artists_raw, list):
        artists_list = artists_raw
    elif artists_raw:
        for sep in (";", ",", "/", " / "):
            if sep in artists_raw:
                artists_list = [artist.strip() for artist in artists_raw.split(sep) if artist.strip()]
                break
        else:
            artists_list = [artists_raw.strip()] if artists_raw.strip() else []
    else:
        artists_list = []
    seen: set[str] = set()
    deduplicated: list[str] = []
    for artist in artists_list:
        if artist and artist not in seen:
            seen.add(artist)
            deduplicated.append(artist)
    return deduplicated


def resolve_artists(all_tags: dict[str, str]) -> tuple[str | None, list[str] | None]:
    """Resolve artist and artists tags with deduplication and fallback logic.

    Handles JSON array values from normalization (e.g., '["Artist1", "Artist2"]').

    Resolution rules:
    - If BOTH exist: Keep artist as single value, artists as deduplicated list
    - If ONLY artists exists: Extract first as artist, keep full list as artists
    - If ONLY artist exists: Use same value for both
    - If neither exists: Return (None, None)

    Args:
        all_tags: Dict of normalized tags (values may be JSON arrays or plain strings)

    Returns:
        Tuple of (artist_str, artists_list) - single artist string and list of all artists

    """
    artist_raw = _parse_tag_value(all_tags.get("artist"))
    artists_raw = _parse_tag_value(all_tags.get("artists"))
    if not artist_raw and (not artists_raw):
        return (None, None)
    artist_str = _extract_artist_string(artist_raw)
    deduplicated = _build_artists_list(artists_raw)
    if not artist_str and deduplicated:
        artist_str = deduplicated[0]
    elif artist_str and (not deduplicated):
        deduplicated = [artist_str]
    return (artist_str, deduplicated or None)


def extract_metadata(file_path: LibraryPath) -> dict[str, Any]:
    """Extract metadata and tags from an audio file.

    Handles format-specific tag extraction based on file extension.
    Extracts the file's own source metadata (artist, album, ISRC, etc.). Nomarr's
    ``nom:`` tags are not read back: they are projections of database truth. The one exception is the
    conversion note, which is the only record of what a converted file was made from.

    Args:
        file_path: LibraryPath to audio file (must be valid)

    Returns:
        Dict with:
        - duration: float | None (seconds)
        - artist: str | None
        - album: str | None
        - title: str | None
        - genre: list[str] (individual genres, split from semicolons)
        - year: int | None
        - track_number: int | None
        - all_tags: dict[str, str] (all tags as strings)
        - isrc: str | None (the file's ISRC field)
        - musicbrainz: dict[str, list[str]] (canonical tag name -> MusicBrainz IDs the file carries)
        - conversion_note: str | None (the file's ``nom:conversionnote``, bookkeeping and not a tag)

    Raises:
        ValueError: If path is invalid
        OSError: If the file cannot be read; the caller decides whether the song or the mount is at fault

    Note:
        Handles MP3 (ID3), M4A/MP4, FLAC and Ogg Opus/Vorbis.
        Multi-value tags in MP3/FLAC are stored as JSON array strings.

    """
    if not file_path.is_valid():
        msg = (
            f"Cannot extract metadata from invalid path ({file_path.status}): {file_path.absolute} - {file_path.reason}"
        )
        raise ValueError(msg)
    path_str = str(file_path.absolute)
    metadata: dict[str, Any] = {
        "duration": None,
        "artist": None,
        "album": None,
        "title": None,
        "genre": [],
        "year": None,
        "track_number": None,
        "all_tags": {},
        "isrc": None,
        "musicbrainz": {},
        "conversion_note": None,
    }
    file_ext = os.path.splitext(path_str)[1].lower()
    try:
        audio = mutagen.File(path_str)  # pyright: ignore[reportPrivateImportUsage]
        if audio is None:
            return metadata
        if hasattr(audio.info, "length"):
            metadata["duration"] = audio.info.length
        if file_ext in (".m4a", ".mp4"):
            _extract_mp4_metadata(audio, metadata)
        elif file_ext == ".flac":
            _extract_flac_metadata(audio, metadata)
        elif file_ext in (".ogg", ".opus"):
            _extract_ogg_metadata(audio, metadata)
        elif file_ext == ".mp3":
            _extract_mp3_metadata(file_path, metadata)
    except ID3NoHeaderError:
        pass  # A file with no ID3 header carries no tags; that is an empty read, not an error.
    return metadata


def resolve_year(all_tags: dict[str, str]) -> int | None:
    """The year the song first came out, from the normalized tags; None when the file has none.

    The original year or date wins; the release's is used only when there is no original.
    A year below ``MIN_REAL_YEAR`` is a placeholder, so the next source is tried.
    """
    for name in YEAR_TAG_SOURCES:
        text = _parse_single_value(all_tags.get(name))
        if not text:
            continue
        try:
            year = int(text[:4])
        except ValueError:
            continue
        if year >= MIN_REAL_YEAR:
            return year
    return None


def _apply_common_tag_fields(metadata: dict[str, Any]) -> None:
    """Populate artist, title, album, genre, label, year, track_number and isrc from all_tags.

    Mutates *metadata* in place. Called after each format-specific normalizer
    has populated ``metadata["all_tags"]``. ISRC is the file's own standard
    field; it is read like the other source metadata, never as a ``nom:`` tag.

    Args:
        metadata: In-progress metadata dict (must already have ``all_tags`` populated).

    """
    artist_value, artists_value = resolve_artists(metadata["all_tags"])
    metadata["title"] = _parse_single_value(metadata["all_tags"].get("title"))
    metadata["artist"] = artist_value
    metadata["artists"] = artists_value
    metadata["album"] = _parse_single_value(metadata["all_tags"].get("album"))
    metadata["album_artist"] = _parse_single_value(metadata["all_tags"].get("album_artist"))
    metadata["genre"] = _parse_multi_values(metadata["all_tags"].get("genre"))
    metadata["label"] = _parse_multi_values(metadata["all_tags"].get("label"))
    metadata["year"] = resolve_year(metadata["all_tags"])
    track_str = _parse_single_value(metadata["all_tags"].get("tracknumber"))
    if track_str:
        with contextlib.suppress(ValueError, IndexError):
            metadata["track_number"] = int(track_str.split("/")[0])
    if artist_value:
        metadata["all_tags"]["artist"] = json.dumps([artist_value], ensure_ascii=False)
    if artists_value:
        metadata["all_tags"]["artists"] = json.dumps(artists_value, ensure_ascii=False)
    metadata["isrc"] = _parse_single_value(metadata["all_tags"].get("isrc"))


def _extract_mp4_metadata(audio: Any, metadata: dict[str, Any]) -> None:
    """Extract metadata from M4A/MP4 files using MP4 atoms."""
    if not isinstance(audio, MP4) or not audio.tags:
        return
    metadata["musicbrainz"] = read_musicbrainz_ids(audio.tags)
    metadata["conversion_note"] = read_conversion_note(audio.tags)
    metadata["all_tags"] = normalize_mp4_tags(audio.tags)
    _apply_common_tag_fields(metadata)


def _extract_flac_metadata(audio: Any, metadata: dict[str, Any]) -> None:
    """Extract metadata from FLAC files using Vorbis comments."""
    if not isinstance(audio, FLAC):
        return
    metadata["musicbrainz"] = read_musicbrainz_ids(audio.tags)
    metadata["conversion_note"] = read_conversion_note(audio.tags)
    metadata["all_tags"] = normalize_vorbis_tags(dict(audio))
    _apply_common_tag_fields(metadata)


def _extract_ogg_metadata(audio: Any, metadata: dict[str, Any]) -> None:
    """Extract metadata from Ogg Opus/Vorbis files (Vorbis comments, as FLAC)."""
    if not isinstance(audio, OggOpus | OggVorbis) or not audio.tags:
        return
    metadata["musicbrainz"] = read_musicbrainz_ids(audio.tags)
    metadata["conversion_note"] = read_conversion_note(audio.tags)
    metadata["all_tags"] = normalize_vorbis_tags(dict(audio.tags))
    _apply_common_tag_fields(metadata)


def _extract_mp3_metadata(file_path: LibraryPath, metadata: dict[str, Any]) -> None:
    """Extract metadata from MP3 files using ID3 tags."""
    try:
        id3 = ID3(str(file_path.absolute))
    except ID3NoHeaderError:
        return  # No ID3 header: no tags, but the duration read from the stream stays.
    metadata["musicbrainz"] = read_musicbrainz_ids(id3)
    metadata["conversion_note"] = read_conversion_note(id3)
    metadata["all_tags"] = normalize_id3_tags(dict(id3))
    _apply_common_tag_fields(metadata)


def compute_chromaprint_and_duration_for_file(path: LibraryPath) -> tuple[str, float | None]:
    """Compute an audio file's chromaprint and the duration of the whole file it decoded.

    Single component call that handles audio loading and chromaprint computation.
    Standardizes on 16kHz sample rate for consistent fingerprinting. The fingerprint
    covers only the leading span of the audio, so the duration is the only thing that
    tells two recordings with the same opening apart.

    Args:
        path: Validated LibraryPath to audio file

    Returns:
        ``(chromaprint, duration_seconds)``; the duration is ``None`` when the decoder
        reported none.

    Raises:
        RuntimeError: If audio loading or chromaprint computation fails
        ValueError: If path is invalid

    """
    try:
        result = load_audio_mono(path, target_sr=16000)
    except AudioLoadCrashError as exc:
        # The loader's own error is not a RuntimeError; callers (tag writes after an
        # outside change, move detection) treat RuntimeError as "no fingerprint".
        raise RuntimeError(str(exc)) from exc
    chromaprint = compute_chromaprint(result.waveform, result.sample_rate)
    return chromaprint, (result.duration if result.duration > 0 else None)


def compute_chromaprint_for_file(path: LibraryPath) -> str:
    """Compute chromaprint for an audio file (see :func:`compute_chromaprint_and_duration_for_file`)."""
    return compute_chromaprint_and_duration_for_file(path)[0]
