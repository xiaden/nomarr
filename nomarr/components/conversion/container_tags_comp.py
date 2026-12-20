"""Tags that are really another container's fields, and removing them from a file.

ffmpeg's ``-map_metadata`` copies an MP4's own fields (``major_brand``,
``compatible_brands``…) and iTunes' encoder data (``iTunSMPB`` gapless
padding, ``iTunNORM`` Sound Check) into whatever it writes as ordinary tags.
In an Opus, Vorbis or FLAC file they describe a container and an encoding the
file does not have. The conversion drops them as it writes; ``clean_file``
removes them from files that already carry them.

What stays: an MP4's own fields in an MP4, and iTunes' ``COMM`` frames in an
MP3 (iTunes writes gapless data there itself); only the ``TXXX`` copies that
ffmpeg makes in an MP3 go.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import mutagen
from mutagen.id3 import ID3FileType
from mutagen.mp4 import MP4

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

# An MP4 container's own fields, as ffmpeg names them when it copies them as tags.
MP4_CONTAINER_KEYS = frozenset(
    {"major_brand", "minor_version", "compatible_brands", "vendor_id", "media_type", "handler_name", "creation_time"}
)
# iTunes' data about the AAC/MP3 encoding: wrong for any other encoding of the audio.
ITUNES_ENCODING_KEYS = frozenset({"itunsmpb", "itunnorm"})
CONTAINER_KEYS = MP4_CONTAINER_KEYS | ITUNES_ENCODING_KEYS
# Files whose tags can carry another container's fields: Vorbis comments and ID3.
# MP4s (.m4a, .mp4, .m4b…) keep their own fields, so they are never opened.
CLEANABLE_EXTENSIONS = frozenset({".opus", ".ogg", ".oga", ".flac", ".mp3"})


def is_container_tag(key: str, values: Iterable[object] = ()) -> bool:
    """Whether a tag copied from another file is that file's container or encoding data.

    A stream's ``language`` comes across as ``und`` ("undetermined"), which says nothing.
    """
    lowered = key.lower()
    if lowered in CONTAINER_KEYS:
        return True
    return lowered == "language" and [str(v).lower() for v in values] == ["und"]


@dataclass(frozen=True)
class CleanResult:
    """The container tags found in one file, and whether they were removed."""

    removed: tuple[str, ...]  # tag names as the file spelt them
    saved: bool


def clean_file(path: Path, *, dry_run: bool = False) -> CleanResult:
    """Remove other containers' fields from one file's tags.

    Raises:
        mutagen.MutagenError: The file could not be read or written.

    """
    audio: Any = mutagen.File(str(path))
    if audio is None or audio.tags is None or isinstance(audio, MP4):
        return CleanResult(removed=(), saved=False)
    tags: Any = audio.tags
    if isinstance(audio, ID3FileType):
        keys = [
            k for k, frame in tags.items() if k.startswith("TXXX:") and is_container_tag(str(frame.desc), frame.text)
        ]
        names = tuple(str(tags[k].desc) for k in keys)
    elif hasattr(tags, "keys") and hasattr(tags, "get"):  # Vorbis comments: Ogg Opus/Vorbis/FLAC
        keys = [k for k in dict.fromkeys(tags.keys()) if is_container_tag(k, tags.get(k) or ())]
        names = tuple(keys)
    else:
        return CleanResult(removed=(), saved=False)
    if not keys or dry_run:
        return CleanResult(removed=names, saved=False)
    for key in keys:
        del tags[key]
    audio.save()
    return CleanResult(removed=names, saved=True)
