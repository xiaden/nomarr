"""Tags that belong to another container, and putting a file's tags right.

ffmpeg's ``-map_metadata`` copies an MP4's own fields (``major_brand``,
``compatible_brands``…) and iTunes' encoder data (``iTunSMPB`` gapless
padding, ``iTunNORM`` Sound Check) into whatever it writes as ordinary tags.
In an Opus, Vorbis or FLAC file they describe a container and an encoding the
file does not have. The conversion drops them as it writes; ``clean_file``
removes them from files that already carry them.

The same copy keeps the names MP4 and ID3 give the MusicBrainz tags (``MusicBrainz
Album Id``). Vorbis comments call them ``MUSICBRAINZ_ALBUMID``, and programs such as
Lidarr read only that name there, so in Opus, Vorbis and FLAC files they are renamed.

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
# MP4 and ID3 names of tags that Vorbis comments spell differently (lower-cased), and the Vorbis name:
# Picard's tag mapping (https://picard-docs.musicbrainz.org/en/appendices/tag_mapping.html), and the
# three Lidarr adds ("Original Date", "Original Year", "MusicBrainz Album Comment").
VORBIS_NAMES = {
    "musicbrainz track id": "MUSICBRAINZ_TRACKID",
    "musicbrainz release track id": "MUSICBRAINZ_RELEASETRACKID",
    "musicbrainz artist id": "MUSICBRAINZ_ARTISTID",
    "musicbrainz album id": "MUSICBRAINZ_ALBUMID",
    "musicbrainz album artist id": "MUSICBRAINZ_ALBUMARTISTID",
    "musicbrainz release group id": "MUSICBRAINZ_RELEASEGROUPID",
    "musicbrainz work id": "MUSICBRAINZ_WORKID",
    "musicbrainz disc id": "MUSICBRAINZ_DISCID",
    "musicbrainz original album id": "MUSICBRAINZ_ORIGINALALBUMID",
    "musicbrainz original artist id": "MUSICBRAINZ_ORIGINALARTISTID",
    "musicbrainz album comment": "MUSICBRAINZ_ALBUMCOMMENT",
    "musicbrainz album status": "RELEASESTATUS",
    "musicbrainz album type": "RELEASETYPE",
    "musicbrainz album release country": "RELEASECOUNTRY",
    "acoustid id": "ACOUSTID_ID",
    "acoustid fingerprint": "ACOUSTID_FINGERPRINT",
    "original date": "ORIGINALDATE",
    "original year": "ORIGINALYEAR",
}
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


def foreign_names(tags: Any) -> dict[str, str]:
    """The Vorbis comments in *tags* that carry an MP4 or ID3 name, and the name each should have.

    A tag whose right name is taken by a different value is left out: neither value may be lost.
    """
    found: dict[str, str] = {}
    for key in dict.fromkeys(k.lower() for k in tags.keys()):  # noqa: SIM118  (iterating yields pairs)
        name = VORBIS_NAMES.get(key)
        if name is not None and (name not in tags or list(tags[name]) == list(tags[key])):
            found[key] = name
    return found


def rename_foreign_names(tags: Any) -> tuple[str, ...]:
    """Give the Vorbis comments in *tags* their Vorbis names; returns the old names."""
    names = foreign_names(tags)
    for key, name in names.items():
        tags[name] = list(tags[key])
        del tags[key]
    return tuple(names)


@dataclass(frozen=True)
class CleanResult:
    """What was wrong with one file's tags, and whether it was put right."""

    removed: tuple[str, ...]  # tag names as the file spelt them
    saved: bool
    renamed: tuple[str, ...] = ()  # the old names, lower-cased

    @property
    def dirty(self) -> bool:
        return bool(self.removed or self.renamed)


def clean_file(path: Path, *, dry_run: bool = False) -> CleanResult:
    """Remove other containers' fields from one file's tags, and give MusicBrainz tags the file's own names.

    Raises:
        mutagen.MutagenError: The file could not be read or written.

    """
    audio: Any = mutagen.File(str(path))
    if audio is None or audio.tags is None or isinstance(audio, MP4):
        return CleanResult(removed=(), saved=False)
    tags: Any = audio.tags
    renamed: tuple[str, ...] = ()
    if isinstance(audio, ID3FileType):
        keys = [
            k for k, frame in tags.items() if k.startswith("TXXX:") and is_container_tag(str(frame.desc), frame.text)
        ]
        names = tuple(str(tags[k].desc) for k in keys)
    elif hasattr(tags, "keys") and hasattr(tags, "get"):  # Vorbis comments: Ogg Opus/Vorbis/FLAC
        keys = [k for k in dict.fromkeys(tags.keys()) if is_container_tag(k, tags.get(k) or ())]
        names = tuple(keys)
        renamed = tuple(foreign_names(tags))
    else:
        return CleanResult(removed=(), saved=False)
    if dry_run or not (keys or renamed):
        return CleanResult(removed=names, saved=False, renamed=renamed)
    for key in keys:
        del tags[key]
    if renamed:
        rename_foreign_names(tags)
    audio.save()
    return CleanResult(removed=names, saved=True, renamed=renamed)
