"""What song path and song alchemy workflows return and refuse with."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nomarr.workflows.navidrome.find_similar_tracks_wf import SimilarTrackResult

if TYPE_CHECKING:
    from nomarr.components.navidrome.descriptor_match_comp import TrackDescriptor

#: A mix song is a similar-track result: a portable descriptor with the opaque locator token and a score.
SongMixResult = SimilarTrackResult


class SongMixSeedError(ValueError):
    """An input song has no stored vector for the backbone (not analysed yet)."""


def to_result(descriptor: TrackDescriptor, score: float) -> SongMixResult:
    """A descriptor with *score* (cosine, clamped to -1..1 because stored vectors are half precision)."""
    return SongMixResult(
        title=descriptor["title"],
        artist=descriptor["artist"],
        album=descriptor["album"],
        album_artist=descriptor["album_artist"],
        duration_ms=descriptor["duration_ms"],
        track_number=descriptor["track_number"],
        disc_number=descriptor["disc_number"],
        year=descriptor["year"],
        nomarr_file_key=descriptor["nomarr_file_key"],
        score=min(1.0, max(-1.0, float(score))),
    )
