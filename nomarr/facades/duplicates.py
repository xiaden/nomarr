"""Song de-duplication (Curate → Duplicates): find copies of the same recording, let the user decide.

Evidence, most trusted first: a shared MusicBrainz recording ID, then an identical audio fingerprint or
near-identical stored vectors, both only with the same length. Nothing is removed unless the user names the file
to keep; "keep both" is remembered per pair, so a reviewed group stays away until a new copy appears.
"""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING

from nomarr.components.library.duplicate_groups_comp import (
    build_groups,
    same_length,
    sound_match_counts,
    sound_pairs,
    sound_similarity_lookup,
)
from nomarr.helpers.constants.duplicates import SCAN_CACHE_SECONDS, SOUND_DUPLICATE_MIN_SIMILARITY
from nomarr.helpers.constants.pipeline_states import SCAN_IN_PROGRESS, WRITE_IN_PROGRESS
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dto.duplicate_dto import DuplicateScan, RemovalResult
from nomarr.helpers.exceptions import LibraryOperationConflict
from nomarr.helpers.song_locator_codec import decode_song_locator
from nomarr.helpers.time_helper import internal_s
from nomarr.workflows.library.remove_duplicate_songs_wf import remove_duplicate_songs_workflow

if TYPE_CHECKING:
    from collections.abc import Sequence

    from nomarr.persistence.db import Database
    from nomarr.services.pipeline_svc import LibraryPipelineService
    from nomarr.services.sound_neighbour_svc import SoundNeighbourService


class DuplicatesFacade:
    """Curate's duplicate songs: scan, keep both, remove the others."""

    def __init__(self, db: Database, neighbours: SoundNeighbourService, pipeline: LibraryPipelineService) -> None:
        self._db = db
        self._neighbours = neighbours
        self._pipeline = pipeline
        self._lock = threading.Lock()
        # One removal at a time, from validation to the last delete: two tabs choosing opposite
        # copies of one group must not each find the other's kept file still there and delete both.
        self._remove_lock = threading.Lock()
        self._cached: tuple[float, DuplicateScan] | None = None

    def scan(self, *, fresh: bool = False) -> DuplicateScan:
        """Every group of duplicates now (a scan under a minute old answers again unless *fresh*)."""
        with self._lock:
            if not fresh and self._cached and internal_s().value - self._cached[0] < SCAN_CACHE_SECONDS:
                return self._cached[1]
            result = self._compute()
            self._cached = (internal_s().value, result)
            return result

    def _compute(self) -> DuplicateScan:
        duplicates = self._db.library.duplicates
        index = self._neighbours.ensure_fresh()
        pairs = sound_pairs(index) if index is not None else []
        evidence = duplicates.exact_evidence()
        songs = list(dict.fromkeys([s for g in evidence for s in g.songs] + [s for p in pairs for s in (p.a, p.b)]))
        facts = duplicates.song_facts(songs)
        dismissed = duplicates.dismissed_pairs(songs)
        similarity = sound_similarity_lookup(index) if index is not None else None
        groups, reviewed = build_groups(evidence, pairs, facts, dismissed, similarity)
        return DuplicateScan(groups=tuple(groups), sound_index_ready=index is not None, dismissed_groups=reviewed)

    def _locator(self, token: str) -> SongIdentity:
        payload = decode_song_locator(token)
        library = self._db.library.get_library_by_uuid(payload.library_uuid)
        if library is None:
            msg = f"Unknown library for song locator: {payload.library_uuid}"
            raise ValueError(msg)
        return SongIdentity(
            library=LibraryIdentity(library_uuid=payload.library_uuid, name=library.name, root_path=library.root_path),
            normalized_path=payload.path,
        )

    def keep_both(self, song_tokens: Sequence[str]) -> int:
        """The user reviewed these songs and keeps all of them: remember every pair; returns the pairs recorded.

        When the songs are all that a cut-off group shows, the songs it does not show are kept with them.

        Raises:
            ValueError: A token is malformed or names an unknown library; fewer than two songs.

        """
        songs = [self._locator(t) for t in song_tokens]
        if len(set(songs)) < 2:
            msg = "Keeping both needs at least two different songs"
            raise ValueError(msg)
        unique = list(dict.fromkeys(songs))
        # A group cut off at the list limit: nobody could mark the songs that are not shown, so keeping the
        # shown ones keeps the whole group. A group shown in full marks only the songs sent.
        shown = set(unique)
        cut_off = next(
            (g for g in self.scan().groups if g.hidden_songs and {m.song.song for m in g.members} == shown), None
        )
        if cut_off is not None:
            unique = [*unique, *cut_off.hidden_songs]
        added = self._db.library.duplicates.dismiss_pairs(
            [(a, b) for i, a in enumerate(unique) for b in unique[i + 1 :]]
        )
        with self._lock:
            self._cached = None
        return added

    def show_again(self, song_tokens: Sequence[str]) -> int:
        """Forget "keep both" for pairs involving these songs; returns the pairs forgotten."""
        forgotten = self._db.library.duplicates.forget_dismissals([self._locator(t) for t in song_tokens])
        with self._lock:
            self._cached = None
        return forgotten

    def remove(self, keep_token: str, remove_tokens: Sequence[str]) -> RemovalResult:
        """Delete the files of *remove_tokens* and their records, keeping *keep_token*.

        Only songs that are in one duplicate group with the kept song right now, and that are tied to
        the kept song itself (not only through a third song), can be removed.

        Raises:
            ValueError: A token is malformed; the songs are not duplicates of the kept one; the kept
                song is among those to remove; a library involved is unknown or set not to change files.
            LibraryOperationConflict: The library is scanning or writing tags.

        """
        with self._remove_lock:
            return self._remove(keep_token, remove_tokens)

    def _remove(self, keep_token: str, remove_tokens: Sequence[str]) -> RemovalResult:
        keep = self._locator(keep_token)
        doomed = list(dict.fromkeys(self._locator(t) for t in remove_tokens))
        if not doomed or keep in doomed:
            msg = "Choose the file to keep and at least one other file to remove"
            raise ValueError(msg)
        group = next(
            (g for g in self.scan(fresh=True).groups if any(m.song.song == keep for m in g.members)),
            None,
        )
        members = {m.song.song for m in group.members} if group else set()
        if group is None or any(song not in members for song in doomed):
            msg = "These songs are no longer duplicates of the kept song; reload the list"
            raise ValueError(msg)
        loose = self._not_tied_to(keep, doomed)
        if loose:
            msg = (
                f"{len(loose)} of the songs to remove are tied to the kept song only through another copy; "
                "keep a song they match directly, or remove them one group at a time"
            )
            raise ValueError(msg)
        for library in {s.library for s in [keep, *doomed]}:
            row = self._db.library.get_library_by_uuid(library.library_uuid)
            if row is None:
                msg = "A library of these songs no longer exists; reload the list"
                raise ValueError(msg)
            if row.file_write_mode == "none":
                msg = f"Library {row.name!r} is set not to change files, so Nomarr will not delete its files"
                raise ValueError(msg)
            status = self._pipeline.get_pipeline_status(row)
            if status is not None and (
                status.scan_state == SCAN_IN_PROGRESS or status.tag_write_state == WRITE_IN_PROGRESS
            ):
                raise LibraryOperationConflict(
                    "remove_duplicates", scan_state=status.scan_state, tag_write_state=status.tag_write_state
                )
        try:
            return remove_duplicate_songs_workflow(self._db, keep, doomed)
        finally:
            with self._lock:
                self._cached = None

    def _not_tied_to(self, keep: SongIdentity, doomed: Sequence[SongIdentity]) -> list[SongIdentity]:
        """The songs of *doomed* with no evidence of their own against *keep*: a shared recording ID,
        a fingerprint match of the same length, or a sound match of the same length and title. A group joins songs through chains, so two
        songs in one group may not be copies of each other."""
        exact = [g for g in self._db.library.duplicates.exact_evidence() if keep in g.songs]
        by_recording = {s for g in exact if g.kind == "recording" for s in g.songs}
        by_fingerprint = {s for g in exact if g.kind == "fingerprint" for s in g.songs}
        index = self._neighbours.ensure_fresh()
        similarity = sound_similarity_lookup(index) if index is not None else None
        facts = self._db.library.duplicates.song_facts([keep, *doomed])
        kept = facts.get(keep)

        def tied(song: SongIdentity) -> bool:
            if song in by_recording:
                return True
            if not same_length(kept, facts.get(song)):
                return False
            if song in by_fingerprint:
                return True
            if not sound_match_counts(kept, facts.get(song)):
                return False
            score = similarity(keep, song) if similarity is not None else None
            return score is not None and score >= SOUND_DUPLICATE_MIN_SIMILARITY

        return [song for song in doomed if not tied(song)]
