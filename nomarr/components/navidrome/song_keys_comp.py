"""The two keys a generated playlist needs of each candidate song: its artist and its same-song key."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from nomarr.components.navidrome.descriptor_match_comp import artist_key, same_song_key

if TYPE_CHECKING:
    from collections.abc import Sequence

    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.db import Database


@dataclass(frozen=True)
class SongKeys:
    """What the artist rule and the one-recording-once rule compare."""

    artist: str
    copy_key: tuple[str, str] | None


def song_keys(db: Database, songs: Sequence[SongIdentity]) -> dict[SongIdentity, SongKeys]:
    """Artist key and same-song key of each song, read for all of them in two queries."""
    if not songs:
        return {}
    titles = db.library.list_song_tags_for_songs(songs, name_starts_with="title")
    artists = db.library.list_song_tags_for_songs(songs, name_starts_with="artist")
    keys: dict[SongIdentity, SongKeys] = {}
    for song in songs:
        title = next((str(a.value) for a in titles.get(song, ()) if a.name == "title"), "")
        artist = next((str(a.value) for a in artists.get(song, ()) if a.name == "artist"), "")
        keys[song] = SongKeys(artist=artist_key(artist), copy_key=same_song_key(title, artist))
    return keys
