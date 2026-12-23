"""Read the MusicBrainz identifiers a file already carries (written by Picard and similar taggers).

Source metadata, never Nomarr's own ``nom:`` tags, and never looked up online. Each container
spells the keys differently:

- ID3: ``UFID:http://musicbrainz.org`` (recording), ``TXXX:MusicBrainz Artist Id`` ...
- MP4: ``----:com.apple.iTunes:MusicBrainz Track Id`` ...
- Vorbis/Opus: ``MUSICBRAINZ_TRACKID`` ...

"Release Track Id" is the track on a release, not the recording, and is not read.
"""

from __future__ import annotations

import re
from typing import Any

from nomarr.helpers.constants.musicbrainz import (
    MB_ARTIST_TAG,
    MB_RECORDING_TAG,
    MB_RELEASE_GROUP_TAG,
    MB_RELEASE_TAG,
    MB_UFID_KEY,
    MB_WORK_TAG,
)

_UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")

#: Normalized key (lower case, no spaces/underscores, no TXXX:/iTunes prefix) -> canonical tag.
_KEYS = {
    "musicbrainztrackid": MB_RECORDING_TAG,
    "musicbrainzrecordingid": MB_RECORDING_TAG,
    "musicbrainzartistid": MB_ARTIST_TAG,
    "musicbrainzalbumid": MB_RELEASE_TAG,
    "musicbrainzreleaseid": MB_RELEASE_TAG,
    "musicbrainzreleasegroupid": MB_RELEASE_GROUP_TAG,
    "musicbrainzworkid": MB_WORK_TAG,
}
_MULTI = {MB_ARTIST_TAG}
_ITUNES_PREFIX = "----:com.apple.itunes:"


def _normalize_key(key: str) -> str:
    k = key.lower()
    k = k.removeprefix("txxx:")
    k = k.removeprefix(_ITUNES_PREFIX)
    return k.replace(" ", "").replace("_", "").replace("-", "")


def _strings(value: Any) -> list[str]:
    items = value if isinstance(value, list | tuple) else [value]
    out: list[str] = []
    for item in items:
        if hasattr(item, "text"):
            out.extend(str(t) for t in item.text)
        elif isinstance(item, bytes):
            out.append(item.decode("utf-8", "ignore"))
        else:
            out.append(str(item))
    return out


def read_musicbrainz_ids(tags: Any) -> dict[str, list[str]]:
    """Canonical tag name -> identifiers (lower case, de-duplicated, in file order), from a mutagen tag mapping.

    Values that are not UUIDs are ignored. Returns only the identifiers the file carries.
    """
    found: dict[str, list[str]] = {}
    if not tags:
        return found
    for key in list(tags.keys()):
        key_text = str(key)
        if key_text.startswith("UFID:"):
            if key_text == MB_UFID_KEY:
                raw = getattr(tags[key], "data", b"")
                text = raw.decode("ascii", "ignore") if isinstance(raw, bytes) else str(raw)
                if _UUID.fullmatch(text):
                    found.setdefault(MB_RECORDING_TAG, []).append(text.lower())
            continue
        name = _KEYS.get(_normalize_key(key_text))
        if name is None:
            continue
        ids = [u.lower() for value in _strings(tags[key]) for u in _UUID.findall(value)]
        bucket = found.setdefault(name, [])
        bucket.extend(i for i in ids if i not in bucket)
    result: dict[str, list[str]] = {}
    for name, ids in found.items():
        if not ids:
            continue
        result[name] = ids if name in _MULTI else ids[:1]
    return result
