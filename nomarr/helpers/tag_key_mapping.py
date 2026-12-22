"""The one place that maps a database tag name to the name a file carries.

The database keeps each ML head's score under its versioned key
(``HeadInfo.build_versioned_tag_key``)::

    nom:{label}_{backbone}_{model_stem}
    nom:not_happy_musicnn_mood_happy-msd-musicnn-1

Files, Navidrome and its smart playlists use the short file name instead::

    nom:{label}                   (nom:happy)
    nom:{label}_{backbone}        (nom:happy_musicnn) only when two registered heads share a label

Every other tag Nomarr writes (``nom:mood-strict``, ``nom_version``) already
names what it means and keeps its name. No other module parses a key.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from typing import TYPE_CHECKING

from nomarr.helpers.constants.file_tags import KNOWN_BACKBONES, NOM_PREFIX

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable

VERSIONED_KEY_FORMAT = "{label}_{backbone}_{model_stem}"
"""The one format of a head's versioned key (without ``nom:``); the builder and the parser both come from it."""

_BACKBONES = "|".join(KNOWN_BACKBONES)
_HEAD_KEY = re.compile(
    "^"
    + VERSIONED_KEY_FORMAT.format(
        label="(?P<label>.+?)",
        backbone=f"(?P<backbone>{_BACKBONES})",
        model_stem=r"(?P<model_stem>.+-\d+)",  # a registered model stem ends in its version: ``...-musicnn-1``
    )
    + "$",
)


def build_head_key(label: str, backbone: str, model_stem: str) -> str:
    """The versioned key (without ``nom:``) under which a head output's score is stored."""
    return VERSIONED_KEY_FORMAT.format(label=label, backbone=backbone, model_stem=model_stem)


@dataclass(frozen=True, slots=True)
class HeadTagKey:
    """The parts of a versioned head tag key that a file name needs."""

    label: str
    backbone: str


def parse_head_tag(db_name: str) -> HeadTagKey | None:
    """Split a versioned head tag key into its label and backbone; ``None`` for any other tag name."""
    match = _HEAD_KEY.match(db_name.removeprefix(NOM_PREFIX))
    if match is None:
        return None
    return HeadTagKey(label=match["label"], backbone=match["backbone"])


def file_label(label: str) -> str:
    """The label as a file name carries it: lower case, whitespace as underscores (``Not happy`` -> ``not_happy``)."""
    return "_".join(label.lower().split())


class FileTagNames:
    """Maps database tag names to file names, given the file labels (``file_label``) that more than one registered head uses."""

    def __init__(self, shared_labels: Collection[str] = ()) -> None:
        self._shared_labels = frozenset(shared_labels)

    def file_name(self, db_name: str) -> str:
        """The name a file carries for the database tag *db_name*."""
        parsed = parse_head_tag(db_name)
        if parsed is None:
            return db_name
        label = file_label(parsed.label)
        if label in self._shared_labels:
            return f"{NOM_PREFIX}{label}_{parsed.backbone}"
        return f"{NOM_PREFIX}{label}"

    def group(self, db_names: Iterable[str]) -> dict[str, list[str]]:
        """Database tag names grouped under their file name, in the order first seen."""
        grouped: dict[str, list[str]] = defaultdict(list)
        for db_name in db_names:
            grouped[self.file_name(db_name)].append(db_name)
        return dict(grouped)


def shared_labels(labels_by_head: Iterable[Iterable[str]]) -> frozenset[str]:
    """Labels that more than one registered head produces (each head's labels given once)."""
    counts: dict[str, int] = defaultdict(int)
    for head_labels in labels_by_head:
        for label in set(head_labels):
            counts[label] += 1
    return frozenset(label for label, count in counts.items() if count > 1)


def is_head_score(db_name: str) -> bool:
    """Whether *db_name* is a versioned head score (a numeric tag)."""
    return parse_head_tag(db_name) is not None


def vorbis_key(file_name: str) -> str:
    """The Vorbis comment key for a file name (``nom:happy`` -> ``NOM_HAPPY``)."""
    return file_name.replace(":", "_").replace("-", "_").upper()


def navidrome_field_name(file_name: str) -> str:
    """The Navidrome field name for a file name (``nom:mood-strict`` -> ``nom_mood_strict``)."""
    return file_name.replace(":", "_").replace("-", "_")
