"""The bulk export for a separate trainer: every analysed song with its whole-song vectors, page by page."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nomarr.components.library.metadata_extraction_comp import resolve_year
from nomarr.components.library.tag_hydration_comp import extract_canonical_metadata
from nomarr.helpers.constants.song_year import YEAR_TAG_SOURCES
from nomarr.helpers.constants.training_export import TRAINING_EXPORT_BACKBONES, TRAINING_EXPORT_TAG_NAMES
from nomarr.helpers.dataclasses.song_tag_dataclass import MOOD_TIER_NAMES
from nomarr.helpers.dto.training_export_dto import ExportPage, ExportSong

if TYPE_CHECKING:
    from collections.abc import Sequence

    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment
    from nomarr.helpers.dto.training_export_dto import ExportVectors
    from nomarr.persistence.db import Database

_VERSIONED_TAGS = tuple(sorted({*TRAINING_EXPORT_TAG_NAMES, *YEAR_TAG_SOURCES, *MOOD_TIER_NAMES}))


class TrainingExportFacade:
    """Reads the training export. It writes nothing."""

    def __init__(self, db: Database) -> None:
        self._db = db

    def page(self, after: SongIdentity | None, limit: int) -> ExportPage:
        """Up to *limit* songs after *after*; the first page (``after`` is ``None``) has the version and counts."""
        # Reading the state hashes the whole export, so only the first page pays for it. It is read before
        # the songs: a change made while they are read shows in the next version.
        state = None
        if after is None:
            state = self._db.ml.get_export_state(TRAINING_EXPORT_BACKBONES, _VERSIONED_TAGS)
        page = self._db.ml.list_export_vectors(TRAINING_EXPORT_BACKBONES, after, limit)
        tags = self._db.library.list_song_tags_for_songs([entry.song for entry in page.songs])
        return ExportPage(
            state=state,
            songs=tuple(_song(entry, tags.get(entry.song, ())) for entry in page.songs),
            next_after=page.next_after,
        )


def _song(entry: ExportVectors, tags: Sequence[SongTagAssignment]) -> ExportSong:
    metadata = extract_canonical_metadata(tags)
    first: dict[str, str] = {}
    moods: dict[str, list[str]] = {name: [] for name in sorted(MOOD_TIER_NAMES)}
    for tag in tags:
        first.setdefault(tag.name, str(tag.value))
        if tag.name in moods:
            moods[tag.name].append(str(tag.value))
    return ExportSong(
        song=entry.song,
        artist=metadata["artist"],
        title=metadata["title"],
        album=metadata["album"],
        year=resolve_year(first),
        genres=tuple(metadata["genres"] or ()),
        moods={name.removeprefix("nom:mood-"): tuple(values) for name, values in moods.items()},
        vectors=entry.vectors,
    )
