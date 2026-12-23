"""Duplicate-song persistence intents (``db.library.duplicates``): evidence queries and reviewed pairs.

Songs cross this boundary as ``SongIdentity`` locators; storage ids and keys stay private.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nomarr.helpers.constants.musicbrainz import MB_RECORDING_TAG
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dto.duplicate_dto import DuplicateSongFacts, EvidenceGroup

if TYPE_CHECKING:
    from collections.abc import Sequence

    from nomarr.persistence.database.duplicate_repo import DuplicateRepository, SongKey
    from nomarr.persistence.database.library_repo import LibraryRepository


class LibraryDuplicatesDb:
    """Evidence of duplicate songs and the pairs the user has reviewed."""

    def __init__(self, *, duplicate_repo: DuplicateRepository, library_repo: LibraryRepository) -> None:
        self._repo = duplicate_repo
        self._library_repo = library_repo

    def _libraries(self) -> tuple[dict[int, LibraryIdentity], dict[str, int]]:
        rows = self._library_repo.list_libraries()
        by_id = {
            int(r["id"]): LibraryIdentity(library_uuid=r["library_uuid"], name=r["name"], root_path=r["path"])
            for r in rows
        }
        return by_id, {r["library_uuid"]: int(r["id"]) for r in rows}

    def _keys(self, songs: Sequence[SongIdentity], ids: dict[str, int]) -> dict[SongIdentity, SongKey]:
        return {s: (ids[s.library.library_uuid], s.normalized_path) for s in songs if s.library.library_uuid in ids}

    def exact_evidence(self) -> list[EvidenceGroup]:
        """Groups tied by a shared MusicBrainz recording ID, then groups tied by an identical fingerprint."""
        by_id, _ = self._libraries()

        def identities(group: list[SongKey]) -> tuple[SongIdentity, ...]:
            return tuple(SongIdentity(library=by_id[lib], normalized_path=path) for lib, path in group if lib in by_id)

        found = [EvidenceGroup("recording", identities(g)) for g in self._repo.recording_groups(MB_RECORDING_TAG)]
        found += [EvidenceGroup("fingerprint", identities(g)) for g in self._repo.fingerprint_groups()]
        return [g for g in found if len(g.songs) > 1]

    def song_facts(self, songs: Sequence[SongIdentity]) -> dict[SongIdentity, DuplicateSongFacts]:
        """What the duplicate list shows for each song that still exists."""
        _, ids = self._libraries()
        keys = self._keys(songs, ids)
        raw = self._repo.song_facts(list(keys.values()), MB_RECORDING_TAG)
        return {song: DuplicateSongFacts(song=song, **raw[key]) for song, key in keys.items() if key in raw}

    def dismissed_pairs(self, songs: Sequence[SongIdentity]) -> set[frozenset[SongIdentity]]:
        """Pairs among *songs* the user reviewed and chose to keep."""
        _, ids = self._libraries()
        keys = self._keys(songs, ids)
        song_of = {v: k for k, v in keys.items()}
        return {
            frozenset(song_of[k] for k in pair)
            for pair in self._repo.dismissed_pairs(list(keys.values()))
            if all(k in song_of for k in pair)
        }

    def dismiss_pairs(self, pairs: Sequence[tuple[SongIdentity, SongIdentity]]) -> int:
        """Record that the user kept both songs of each pair; returns the pairs that were new."""
        _, ids = self._libraries()
        keyed = self._keys([s for pair in pairs for s in pair], ids)
        return self._repo.dismiss_pairs([(keyed[a], keyed[b]) for a, b in pairs if a in keyed and b in keyed])

    def forget_dismissals(self, songs: Sequence[SongIdentity]) -> int:
        """Show the reviewed pairs that involve *songs* again."""
        _, ids = self._libraries()
        return self._repo.forget_dismissals(list(self._keys(songs, ids).values()))
