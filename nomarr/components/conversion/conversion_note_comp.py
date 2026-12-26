"""The conversion note a file carries: what it was made from (or that its song was dismissed).

Written by the tag writer as ``nom:conversionnote`` (ID3 TXXX, MP4 freeform atom, Vorbis comment) and
read back by the scan, so a library that was cleared gets its source records back from the files.
The text is ``format_policy_comp.source_label``'s, so a note that is not one is ignored.
"""

from __future__ import annotations

from typing import Any

from nomarr.components.conversion.format_policy_comp import parse_source_label
from nomarr.helpers.constants.file_tags import CONVERSION_NOTE_NAME, ITUNES_FREEFORM_PREFIX
from nomarr.helpers.tag_key_mapping import vorbis_key

_ID3_PREFIX = "TXXX:"
_NOTE_KEY = vorbis_key(CONVERSION_NOTE_NAME)


def read_conversion_note(tags: Any) -> str | None:
    """The file's conversion note from a mutagen tag mapping; ``None`` when it has none or it is not a label."""
    if not tags:
        return None
    for key in list(tags.keys()):
        name = str(key).removeprefix(_ID3_PREFIX).removeprefix(ITUNES_FREEFORM_PREFIX)
        if vorbis_key(name) != _NOTE_KEY:
            continue
        value = tags[key]
        item = value[0] if isinstance(value, list | tuple) and value else value
        if hasattr(item, "text"):
            item = item.text[0] if item.text else ""
        text = (item.decode("utf-8", "ignore") if isinstance(item, bytes) else str(item)).strip()
        if text and parse_source_label(text) is not None:
            return text
    return None
