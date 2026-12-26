"""Typed input contract for the song hydration persistence intent.

``HydrateSongInput`` is a persistence-facing data transfer object that
carries already-prepared values from the extraction layer into the atomic
``db.library.songs.hydrate_song`` / ``hydrate_songs_batch`` intents.

It deliberately contains NO filesystem-extraction or database-row fields:
metadata extraction, tag parsing, canonical
metadata derivation, and filesystem path resolution all happen in components
(never in persistence). Persistence receives already parsed values and
atomically stores them.

Rules: import only from stdlib and ``typing`` (no ``nomarr.*`` imports),
and contain only dataclass/type definitions with no business logic.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence


@dataclass(frozen=True)
class HydrateSongInput:
    """A single song's fully-parsed hydration payload.

    This is the complete input to one logical hydration unit of work. The
    persistence facade owns storing all of it atomically and idempotently.

    Attributes:
        entity_tags: Mapping of entity/tag relationship name → values (e.g.
            artist, artists, album, label, genre, year).
        metadata_cache: Forward-compatibility fields accepted by the
            contract for future use but never persisted — no song-row
            metadata-cache columns exist per ADR-045 (tags are the sole
            source of derived metadata). If present, holds computed
            sorted-array strings (artist/artists/album/labels/genres/year,
            plus bpm/key/title/tracknumber/discnumber).
        duration_seconds: Optional duration to store. Persistence treats this
            as one-shot: it must not overwrite an already-present duration.
        conversion_source: The source record the file's own conversion note holds (see
            ``format_policy_comp.source_label``), with ``reacquire_reason`` derived from it by the
            extraction layer. Persistence stores them only for a song that has no source record.
        read_stat: The song's ``(file_size, modified_time)`` as stored when the file was read. When
            set, persistence hydrates the song only while its stored values are still these: a scan
            that recorded a change meanwhile leaves the song to be read again.

    Song identity is supplied separately by the locator-addressed
    persistence intent; this payload contains only parsed values.

    The dataclass is frozen (immutable) and holds no extraction logic or
    database-row state.
    """

    entity_tags: Mapping[str, Sequence[str | int | float]]
    metadata_cache: Mapping[str, str | int | float | list[str] | None]
    duration_seconds: float | None = None
    conversion_source: str | None = None
    reacquire_reason: str | None = None
    read_stat: tuple[int, int] | None = None
