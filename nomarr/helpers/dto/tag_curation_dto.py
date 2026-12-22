"""DTOs for tag curation operations (rename, merge, split, commit)."""

from __future__ import annotations

from typing import TypedDict


class RelinkResult(TypedDict):
    moved: int
    skipped: int
    source_orphaned: bool


class TagValueItem(TypedDict):
    """Service-facing projection for one listed tag value.

    ``namespace`` carries the complete natural identity so the HTTP interface
    encoder can emit a namespace-distinct opaque handle; it is an internal
    service/DTO field, not a public response field (the web response model
    exposes only ``id``/``name``/``value``/``song_count``).
    """

    id: str
    name: str
    value: str
    namespace: str
    song_count: int


class TagListResult(TypedDict):
    tags: list[TagValueItem]
    total: int


# Curation counts (ASR 20261221-173300): ``changed_song_tags`` are song-tag
# links re-pointed to another tag; ``removed_song_tags`` are links dropped
# because the song already carried the target tag (a merge) or because the edit
# took the tag off the song; ``removed_tags`` are tag definitions that stopped
# existing because no song carries them any more.


class RenameResult(TypedDict):
    added_tags: int
    changed_song_tags: int
    removed_song_tags: int
    removed_tags: int


class MergeResult(TypedDict):
    changed_song_tags: int
    removed_song_tags: int
    removed_tags: int


class SplitResult(TypedDict):
    added_tags: int
    changed_song_tags: int
    removed_song_tags: int
    removed_tags: int
    missing_songs: int
    missing_song_tags: int


class RemoveResult(TypedDict):
    removed_song_tags: int
    removed_tags: int
    missing_songs: int
    missing_song_tags: int


class AddResult(TypedDict):
    added_song_tags: int
    added_tags: int
    unchanged_song_tags: int
    missing_songs: int


class UpdateSongTagsCounts(TypedDict):
    added_song_tags: int
    removed_song_tags: int
    added_tags: int
    removed_tags: int


class CommitResult(TypedDict):
    started: bool
    pending_files: int


class TagSongItem(TypedDict):
    """One tag-linked song row in the curation browse projection.

    ``file_id`` is an opaque ``nom1`` SongLocator token, not a generated
    integer. It is not stable across a root move and must never be parsed,
    compared to an integer, or used as a foreign key.
    """

    file_id: str
    title: str
    artist: str
    album: str
    path: str
