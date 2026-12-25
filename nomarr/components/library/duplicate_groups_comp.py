"""Group songs that are the same recording held more than once, and say how sure each group is.

Pure logic over evidence read elsewhere. Evidence, most trusted first: a shared MusicBrainz recording
ID, then an identical audio fingerprint or near-identical stored vectors, both only with the same
length (the fingerprint covers the first minute, which different edits of a song share), and the
vectors only with the same title (they do not hear language or lyrics). Nothing
here decides anything for the user: a group is a suggestion with its evidence and the differences
between its files.
"""

from __future__ import annotations

import unicodedata
from itertools import pairwise
from typing import TYPE_CHECKING

import numpy as np

from nomarr.helpers.constants.duplicates import (
    DUPLICATE_MAX_DURATION_DIFF_S,
    LOSSLESS_EXTENSIONS,
    MAX_GROUP_SONGS,
    SOUND_DOUBT_BELOW_SIMILARITY,
    SOUND_DUPLICATE_MIN_SIMILARITY,
)
from nomarr.helpers.dto.duplicate_dto import (
    EVIDENCE_ORDER,
    DuplicateGroup,
    DuplicateMember,
    DuplicateSongFacts,
    EvidenceGroup,
    EvidenceKind,
    SoundPair,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence

    from nomarr.components.ml.vectors.ml_sound_neighbour_comp import SoundNeighbourIndex
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity


def sound_pairs(index: SoundNeighbourIndex, min_similarity: float = SOUND_DUPLICATE_MIN_SIMILARITY) -> list[SoundPair]:
    """Every pair of songs whose vectors are at least *min_similarity* alike (each pair once)."""
    rows, cols = np.nonzero(np.asarray(index.similarity) >= min_similarity)
    seen: set[tuple[int, int]] = set()
    pairs: list[SoundPair] = []
    for r, c in zip(rows.tolist(), cols.tolist(), strict=True):
        other = int(index.neighbours[r, c])
        key = (min(r, other), max(r, other))
        if key in seen:
            continue
        seen.add(key)
        pairs.append(SoundPair(index.songs[r], index.songs[other], float(index.similarity[r, c])))
    return pairs


def sound_similarity_lookup(index: SoundNeighbourIndex) -> Callable[[SongIdentity, SongIdentity], float | None]:
    """Cosine similarity of two songs from the index's neighbour lists; ``None`` when neither lists the other."""

    def lookup(a: SongIdentity, b: SongIdentity) -> float | None:
        for x, y in ((a, b), (b, a)):
            i, j = index.position.get(x), index.position.get(y)
            if i is None or j is None:
                continue
            hit = np.nonzero(np.asarray(index.neighbours[i]) == j)[0]
            if hit.size:
                return float(index.similarity[i, int(hit[0])])
        return None

    return lookup


def copy_rank_key(facts: DuplicateSongFacts) -> tuple[int, float, int, str]:
    """Sort key putting the copy worth keeping first: lossless, then higher bitrate, larger file, shorter path."""
    extension = facts.path.rsplit(".", 1)[-1].lower() if "." in facts.path else ""
    lossless = 0 if extension in LOSSLESS_EXTENSIONS else 1
    kbps = facts.file_size * 8 / facts.duration_seconds / 1000 if facts.duration_seconds else 0.0
    return (lossless, -kbps, -facts.file_size, facts.path)


def same_length(a: DuplicateSongFacts | None, b: DuplicateSongFacts | None) -> bool:
    """Whether both songs' lengths are known and close enough to be the same recording."""
    if a is None or b is None or a.duration_seconds is None or b.duration_seconds is None:
        return False
    return abs(a.duration_seconds - b.duration_seconds) <= DUPLICATE_MAX_DURATION_DIFF_S


def _title_letters(title: str) -> str:
    """*title* without case, spaces and punctuation; accents and every word (also "live", "English ver.") stay."""
    return "".join(ch for ch in unicodedata.normalize("NFKC", title).casefold() if ch.isalnum())


def sound_match_counts(a: DuplicateSongFacts | None, b: DuplicateSongFacts | None) -> bool:
    """Whether a near-identical sound may tie these songs: the same length and the same title.

    The vectors do not hear language or lyrics: a Japanese or English version, an instrumental and a
    censored version of a song all pass the similarity bar.
    """
    if a is None or b is None or not same_length(a, b):
        return False
    title = _title_letters(a.title)
    return bool(title) and title == _title_letters(b.title)


class _Groups:
    def __init__(self) -> None:
        self._parent: dict[SongIdentity, SongIdentity] = {}
        self.kinds: dict[SongIdentity, set[EvidenceKind]] = {}

    def find(self, song: SongIdentity) -> SongIdentity:
        self._parent.setdefault(song, song)
        root = song
        while self._parent[root] != root:
            root = self._parent[root]
        while self._parent[song] != root:
            self._parent[song], song = root, self._parent[song]
        return root

    def join(self, songs: Iterable[SongIdentity], kind: EvidenceKind) -> None:
        songs = list(songs)
        roots = {self.find(s) for s in songs}
        if len(roots) > 1:
            first, *rest = roots
            for other in rest:
                self._parent[other] = first
                self.kinds.setdefault(first, set()).update(self.kinds.pop(other, set()))
        self.kinds.setdefault(self.find(songs[0]), set()).add(kind)

    def components(self) -> dict[SongIdentity, list[SongIdentity]]:
        out: dict[SongIdentity, list[SongIdentity]] = {}
        for song in list(self._parent):
            out.setdefault(self.find(song), []).append(song)
        return out


def build_groups(
    evidence: Sequence[EvidenceGroup],
    pairs: Sequence[SoundPair],
    facts: Mapping[SongIdentity, DuplicateSongFacts],
    dismissed: set[frozenset[SongIdentity]],
    similarity: Callable[[SongIdentity, SongIdentity], float | None] | None = None,
) -> tuple[list[DuplicateGroup], int]:
    """Groups of songs tied by evidence, strongest first, and how many groups the user already reviewed.

    A fingerprint or sound match counts only when both songs' lengths are known and differ by little,
    a sound match also only when the titles are the same. A group the user
    reviewed (every pair of its songs marked "keep both") is left out; a new copy makes it reappear.
    """
    union = _Groups()
    for group in evidence:
        present = [s for s in group.songs if s in facts]
        if group.kind == "fingerprint":
            # Neighbours by length: songs further apart than the limit are joined only through one between them.
            timed = sorted(
                (facts[s] for s in present if facts[s].duration_seconds is not None),
                key=lambda f: f.duration_seconds or 0.0,
            )
            for shorter, longer in pairwise(timed):
                if same_length(shorter, longer):
                    union.join([shorter.song, longer.song], group.kind)
        elif len(present) > 1:
            union.join(present, group.kind)
    for pair in pairs:
        if sound_match_counts(facts.get(pair.a), facts.get(pair.b)):
            union.join([pair.a, pair.b], "sound")

    groups: list[DuplicateGroup] = []
    reviewed = 0
    for root, songs in union.components().items():
        if len(songs) < 2:
            continue
        if all(frozenset({a, b}) in dismissed for i, a in enumerate(songs) for b in songs[i + 1 :]):
            reviewed += 1
            continue
        ordered = sorted((facts[s] for s in songs), key=copy_rank_key)
        keeper = ordered[0]
        truncated = max(0, len(ordered) - MAX_GROUP_SONGS)
        members = []
        for f in ordered[:MAX_GROUP_SONGS]:
            sim = None if f is keeper or similarity is None else similarity(keeper.song, f.song)
            diff = (
                abs(f.duration_seconds - keeper.duration_seconds)
                if f.duration_seconds is not None and keeper.duration_seconds is not None and f is not keeper
                else None
            )
            members.append(
                DuplicateMember(
                    song=f,
                    suggested_keeper=f is keeper,
                    sound_similarity=sim,
                    sound_doubt=sim is not None and sim < SOUND_DOUBT_BELOW_SIMILARITY,
                    duration_diff_s=diff,
                )
            )
        kinds = tuple(k for k in EVIDENCE_ORDER if k in union.kinds.get(root, set()))
        groups.append(
            DuplicateGroup(
                strength=kinds[0],
                evidence=kinds,
                members=tuple(members),
                truncated=truncated,
                hidden_songs=tuple(f.song for f in ordered[MAX_GROUP_SONGS:]),
            )
        )
    groups.sort(
        key=lambda g: (
            EVIDENCE_ORDER.index(g.strength),
            -len(g.members),
            g.members[0].song.artist.lower(),
            g.members[0].song.title.lower(),
        )
    )
    return groups, reviewed
