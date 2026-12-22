"""Tag reading operations - extract tags from audio files."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

import mutagen

from nomarr.helpers.dataclasses.tags_dataclass import Tag, Tags

if TYPE_CHECKING:
    from nomarr.helpers.dto.path_dto import LibraryPath

logger = logging.getLogger(__name__)


def read_tags_from_file(path: LibraryPath, namespace: str) -> Tags | None:
    """Read namespaced tags from an audio file.

    Returns ``None`` when the file contains no namespaced tags.
    """
    if not path.is_valid():
        msg = f"Cannot read tags from invalid path ({path.status}): {path.absolute} - {path.reason}"
        raise ValueError(msg)

    try:
        path_str = str(path.absolute)
        ext = Path(path_str).suffix.lower()

        if ext == ".mp3":
            audio = mutagen.File(path_str)
            if audio is None:
                msg = f"Failed to load MP3 file: {path_str}"
                raise ValueError(msg)
            tag_dict = _extract_id3_tags(audio, namespace)

        elif ext in (".m4a", ".mp4", ".m4b", ".m4p"):
            audio = mutagen.File(path_str)
            if audio is None:
                msg = f"Failed to load MP4 file: {path_str}"
                raise ValueError(msg)
            tag_dict = _extract_mp4_tags(audio, namespace)

        elif ext in (".flac", ".ogg", ".opus"):
            audio = mutagen.File(path_str)
            if audio is None:
                msg = f"Failed to load Vorbis file: {path_str}"
                raise ValueError(msg)
            tag_dict = _extract_vorbis_tags(audio, namespace)

        else:
            msg = f"Unsupported audio format: {ext}"
            raise ValueError(msg)

        if not tag_dict:
            return None

        items = tuple(Tag(name=k, values=tuple(v if isinstance(v, list) else [v])) for k, v in tag_dict.items())
        return Tags(items=items)

    except (OSError, ValueError, mutagen.MutagenError) as e:
        logger.exception("[tagging] Failed to read tags from %s", path_str)
        msg = f"Failed to read tags: {e}"
        raise RuntimeError(msg) from e


def _extract_id3_tags(audio: mutagen.FileType, namespace: str) -> dict[str, list[str]]:
    """Extract namespaced tags from ID3v2 TXXX frames."""
    tags: dict[str, list[str]] = {}
    if not hasattr(audio, "tags") or not audio.tags:
        return tags

    for key in audio.tags:
        if not isinstance(key, str) or not key.startswith("TXXX:"):
            continue

        tag_name = key[5:]  # Remove "TXXX:" prefix
        if not tag_name.startswith(f"{namespace}:"):
            continue

        clean_name = tag_name[len(namespace) + 1 :]  # Remove namespace prefix
        values = audio.tags[key].text

        tags[clean_name] = list(values)

    return tags


def _extract_mp4_tags(audio: mutagen.FileType, namespace: str) -> dict[str, list[str]]:
    """Extract namespaced tags from MP4 freeform atoms."""
    tags: dict[str, list[str]] = {}
    if audio.tags is None or not hasattr(audio.tags, "items"):
        return tags

    for key, value in audio.tags.items():
        if not isinstance(key, str) or not key.startswith("----:com.apple.iTunes:"):
            continue

        tag_name = key[22:]  # Remove "----:com.apple.iTunes:" prefix
        if not tag_name.startswith(f"{namespace}:"):
            continue

        clean_name = tag_name[len(namespace) + 1 :]  # Remove namespace prefix

        # MP4 freeform atoms are lists of MP4FreeForm objects
        try:
            if isinstance(value, list):
                decoded = []
                for item in value:
                    if isinstance(item, bytes) or hasattr(item, "decode"):
                        decoded.append(item.decode("utf-8"))
                    else:
                        decoded.append(str(item))
                tags[clean_name] = decoded
            else:
                decoded_val = value.decode("utf-8") if isinstance(value, bytes) else str(value)
                tags[clean_name] = [decoded_val]
        except (OSError, UnicodeDecodeError) as e:
            logger.warning("[tagging] Failed to decode tag %s: %s", key, e)
            continue

    return tags


def _extract_vorbis_tags(audio: mutagen.FileType, namespace: str) -> dict[str, list[str]]:
    """Extract namespaced tags from Vorbis comments."""
    tags: dict[str, list[str]] = {}
    if not hasattr(audio, "tags") or not audio.tags:
        return tags

    # Convert namespace to uppercase with underscore for Vorbis format
    vorbis_prefix = f"{namespace.upper()}_"

    for key, values in audio.tags.items():
        if not isinstance(key, str) or not key.upper().startswith(vorbis_prefix):
            continue

        clean_name = key[len(vorbis_prefix) :].lower().replace("_", "-")
        tags[clean_name] = list(values)

    return tags
