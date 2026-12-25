"""Value objects of song de-duplication (Curate > Duplicates)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity

#: Evidence, most trusted first.
EvidenceKind = Literal["recording", "fingerprint", "sound"]
EVIDENCE_ORDER: tuple[EvidenceKind, ...] = ("recording", "fingerprint", "sound")


@dataclass(frozen=True, slots=True)
class DuplicateSongFacts:
    """What the list shows about one song."""

    song: SongIdentity
    path: str
    file_size: int
    duration_seconds: float | None
    title: str
    artist: str
    album: str
    recording_id: str | None


@dataclass(frozen=True, slots=True)
class EvidenceGroup:
    """Songs one kind of evidence ties together (a shared recording ID, an identical fingerprint)."""

    kind: EvidenceKind
    songs: tuple[SongIdentity, ...]


@dataclass(frozen=True, slots=True)
class SoundPair:
    """Two songs whose stored vectors are near-identical."""

    a: SongIdentity
    b: SongIdentity
    similarity: float


@dataclass(frozen=True, slots=True)
class DuplicateMember:
    song: DuplicateSongFacts
    #: Suggested keeper (best copy); a suggestion only.
    suggested_keeper: bool
    #: Cosine similarity to the suggested keeper, when the sound index knows it.
    sound_similarity: float | None
    #: Sounds clearly different from the keeper though other evidence ties them together.
    sound_doubt: bool
    #: Length difference to the keeper, seconds.
    duration_diff_s: float | None


@dataclass(frozen=True, slots=True)
class DuplicateGroup:
    #: Strongest evidence in the group.
    strength: EvidenceKind
    #: Every kind of evidence found in it, most trusted first.
    evidence: tuple[EvidenceKind, ...]
    members: tuple[DuplicateMember, ...]
    #: Songs beyond the list limit, left out.
    truncated: int = 0
    #: The songs left out by the limit, so a decision about the group can cover them too.
    hidden_songs: tuple[SongIdentity, ...] = ()
    notes: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class DuplicateScan:
    """All groups found, strongest first, plus whether the sound evidence was available."""

    groups: tuple[DuplicateGroup, ...]
    sound_index_ready: bool
    #: Groups reviewed ("keep both") and left out of ``groups``.
    dismissed_groups: int


@dataclass(frozen=True, slots=True)
class RemovalResult:
    removed: int
    failed: tuple[tuple[str, str], ...]  # (path, reason)
