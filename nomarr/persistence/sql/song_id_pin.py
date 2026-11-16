"""Resolve a song locator to its storage id once per unit of work, not once per step.

A worker's write for one song runs about nine facade operations (tags, fingerprint,
inference results, state transitions, last-tagged, claim release). Each resolved the
same ``SongIdentity`` again: a library lookup plus a song lookup, nine times over.
Inside :func:`pinned_song_ids`, the persistence resolvers remember what they resolved
and reuse it. Outside it they behave exactly as before.

The pin is per thread (a ``ContextVar``; a new thread starts without one) and only
lives for the ``with`` block, so a song moved or removed by another writer is seen
at the next unit of work. Only successful resolutions are remembered.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator

    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity

_PINNED: ContextVar[dict[SongIdentity, int] | None] = ContextVar("nomarr_pinned_song_ids", default=None)
_PINNED_LIBRARIES: ContextVar[dict[str, int] | None] = ContextVar("nomarr_pinned_library_ids", default=None)


@contextmanager
def pinned_song_ids() -> Iterator[None]:
    """Within the block, each song locator (and its library) is resolved at most once."""
    token = _PINNED.set({})
    library_token = _PINNED_LIBRARIES.set({})
    try:
        yield
    finally:
        _PINNED_LIBRARIES.reset(library_token)
        _PINNED.reset(token)


def pinned_id(song: SongIdentity) -> int | None:
    """The id resolved for *song* earlier in this block, if any."""
    pinned = _PINNED.get()
    return pinned.get(song) if pinned is not None else None


def pinned_library_id(library_uuid: str) -> int | None:
    """The library id resolved for *library_uuid* earlier in this block, if any."""
    pinned = _PINNED_LIBRARIES.get()
    return pinned.get(library_uuid) if pinned is not None else None


def remember_library(library_uuid: str, library_id: int | None) -> int | None:
    """Keep a successful library resolution for the rest of the block; returns *library_id*."""
    pinned = _PINNED_LIBRARIES.get()
    if pinned is not None and library_id is not None:
        pinned[library_uuid] = int(library_id)
    return library_id


def remember(song: SongIdentity, song_id: int | None) -> int | None:
    """Keep a successful resolution for the rest of the block; returns *song_id*."""
    pinned = _PINNED.get()
    if pinned is not None and song_id is not None:
        pinned[song] = int(song_id)
    return song_id
