"""Track matcher for matching playlist tracks against library.

Implements tiered matching strategy:
0. MusicBrainz recording ID exact match (highest confidence)
1. ISRC exact match
2. Title + Artist exact match (normalized)
3. Fuzzy match with configurable threshold
"""

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

from rapidfuzz import fuzz, process

from nomarr.components.playlist_import.metadata_normalizer_comp import (
    has_live_note,
    normalize_artist,
    normalize_title,
    normalize_title_with_note,
)
from nomarr.helpers.constants.playlist_import import FUZZY_ARTIST_WEIGHT, FUZZY_FLOOR_MARGIN, FUZZY_TITLE_WEIGHT
from nomarr.helpers.dto.playlist_import_dto import MatchedFileInfo, MatchResult, PlaylistTrackInput
from nomarr.helpers.song_locator_codec import encode_song_locator

if TYPE_CHECKING:
    from nomarr.components.library.song_query_types import TrackSong
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity

logger = logging.getLogger(__name__)

# Match confidence thresholds
FUZZY_HIGH_THRESHOLD = 85  # High confidence fuzzy match
FUZZY_LOW_THRESHOLD = 70  # Ambiguous match (needs review)

# A title below this cannot reach FUZZY_LOW_THRESHOLD even with a perfect artist.
_TITLE_SCORE_FLOOR = (FUZZY_LOW_THRESHOLD - 100 * FUZZY_ARTIST_WEIGHT) / FUZZY_TITLE_WEIGHT - FUZZY_FLOOR_MARGIN


def _token_sorted(text: str) -> str:
    """The form ``fuzz.token_sort_ratio`` compares: whitespace-separated words in sorted order."""
    return " ".join(sorted(text.split()))


class _LibraryIndex:
    """The library looked up by key, so a playlist track does not walk every song.

    The first song in library order wins each recording ID and ISRC; the songs sharing a normalized
    title and artist are kept in library order. The distinct titles are held in comparable form:
    ``fuzz.ratio`` of two token-sorted titles is ``fuzz.token_sort_ratio`` of the originals, and
    ``process.extract`` drops titles below the floor without scoring them in full.
    """

    def __init__(self, library_tracks: list[LibraryTrack]) -> None:
        self.library_tracks = library_tracks
        self.by_recording: dict[str, LibraryTrack] = {}
        self.by_isrc: dict[str, LibraryTrack] = {}
        self.by_title_artist: dict[tuple[str, str], list[LibraryTrack]] = {}
        positions: dict[str, list[int]] = {}
        for position, lib_track in enumerate(library_tracks):
            if lib_track.recording_id:
                self.by_recording.setdefault(lib_track.recording_id.lower(), lib_track)
            if lib_track.isrc:
                self.by_isrc.setdefault(lib_track.isrc.upper(), lib_track)
            self.by_title_artist.setdefault((lib_track.normalized_title, lib_track.normalized_artist), []).append(
                lib_track
            )
            positions.setdefault(_token_sorted(lib_track.normalized_title), []).append(position)
        self.titles = list(positions)
        self.positions = list(positions.values())

    def candidates(self, input_title_norm: str, input_artist_norm: str) -> list[tuple[float, LibraryTrack]]:
        """Library tracks scoring at least FUZZY_LOW_THRESHOLD, in library order."""
        hits = process.extract(
            _token_sorted(input_title_norm),
            self.titles,
            scorer=fuzz.ratio,
            score_cutoff=_TITLE_SCORE_FLOOR,
            limit=None,
        )
        title_scores = {position: score for _, score, index in hits for position in self.positions[index]}
        artist_scores: dict[str, float] = {}
        candidates: list[tuple[float, LibraryTrack]] = []
        for position in sorted(title_scores):
            lib_track = self.library_tracks[position]
            artist = lib_track.normalized_artist
            if artist not in artist_scores:
                artist_scores[artist] = fuzz.token_sort_ratio(input_artist_norm, artist)
            combined_score = (title_scores[position] * FUZZY_TITLE_WEIGHT) + (
                artist_scores[artist] * FUZZY_ARTIST_WEIGHT
            )
            if combined_score >= FUZZY_LOW_THRESHOLD:
                candidates.append((combined_score, lib_track))
        return candidates


@dataclass(frozen=True)
class LibraryTrack:
    """A semantic library track for matching, addressed by its mutable locator.

    Carries the resolved ``SongIdentity`` so a successful match can be projected
    to an opaque ``nom1`` token at the boundary. There is no generated integer
    handle, raw row/dict, or path-to-ID heuristic.
    """

    song_identity: SongIdentity
    file_path: str
    title: str
    artist: str
    album: str | None
    isrc: str | None
    recording_id: str | None
    # Pre-normalized versions for matching
    normalized_title: str
    normalized_artist: str
    # The title with its version note kept, and whether that note marks a live recording
    title_with_note: str
    is_live: bool

    @classmethod
    def from_track_song(cls, locator: SongIdentity, track: TrackSong) -> LibraryTrack:
        """Build a semantic ``LibraryTrack`` from a typed ``TrackSong`` carrier.

        ``locator`` is the UUID-bearing ``SongIdentity`` resolved by the public
        carrier projection; ``track`` supplies the semantic song, ADR-045
        metadata, and derived ``isrc``. A non-string or absent metadata value is
        treated as absent rather than coerced.
        """
        metadata = track.metadata
        title_value = metadata.get("title")
        artist_value = metadata.get("artist")
        album_value = metadata.get("album")
        title = title_value if isinstance(title_value, str) else ""
        artist = artist_value if isinstance(artist_value, str) else ""
        album = album_value if isinstance(album_value, str) else None
        return cls(
            song_identity=locator,
            file_path=track.song.path,
            title=title,
            artist=artist,
            album=album,
            isrc=track.isrc,
            recording_id=track.recording_id,
            normalized_title=normalize_title(title),
            normalized_artist=normalize_artist(artist),
            title_with_note=normalize_title_with_note(title),
            is_live=has_live_note(title),
        )


def _to_file_info(lib_track: LibraryTrack) -> MatchedFileInfo:
    """Project a semantic ``LibraryTrack`` to an opaque-locator ``MatchedFileInfo``."""
    return MatchedFileInfo(
        path=lib_track.file_path,
        file_id=encode_song_locator(lib_track.song_identity),
        title=lib_track.title,
        artist=lib_track.artist,
        album=lib_track.album,
    )


def match_track(
    input_track: PlaylistTrackInput,
    library_tracks: list[LibraryTrack],
    *,
    library_index: _LibraryIndex | None = None,
) -> MatchResult:
    """Match a single playlist track against library tracks.

    Tries matching strategies in order of confidence:
    0. MusicBrainz recording ID exact match
    1. ISRC exact match
    2. Title + Artist exact match (normalized)
    3. Fuzzy title match with artist verification

    Args:
        input_track: Track from streaming playlist to match
        library_tracks: List of library tracks to search
        library_index: Index of ``library_tracks`` shared by a batch (built here when omitted)

    Returns:
        MatchResult with status, confidence, and matched file info

    """
    if not library_tracks:
        return MatchResult(
            input_track=input_track,
            status="not_found",
            confidence=0.0,
        )

    # Pre-normalize input track
    input_title_norm = normalize_title(input_track.title)
    input_artist_norm = normalize_artist(input_track.artist)

    # Strategy 0: MusicBrainz recording ID (one ID names one recording)
    library_index = library_index or _LibraryIndex(library_tracks)
    if input_track.recording_id:
        lib_track = library_index.by_recording.get(input_track.recording_id.lower())
        if lib_track is not None:
            return MatchResult(
                input_track=input_track,
                status="exact_recording",
                confidence=1.0,
                matched_file=_to_file_info(lib_track),
            )

    # Strategy 1: ISRC exact match
    if input_track.isrc:
        lib_track = library_index.by_isrc.get(input_track.isrc.upper())
        if lib_track is not None:
            return MatchResult(
                input_track=input_track,
                status="exact_isrc",
                confidence=1.0,
                matched_file=_to_file_info(lib_track),
            )

    # Strategy 2: Exact normalized title + artist match. Among several songs that match, the one
    # with the same version note wins, then one that agrees on being live, then the first.
    exact = _best_exact_match(input_track, library_index.by_title_artist.get((input_title_norm, input_artist_norm), []))
    if exact is not None:
        return MatchResult(
            input_track=input_track,
            status="exact_metadata",
            confidence=0.95,
            matched_file=_to_file_info(exact),
        )

    # Strategy 3: Fuzzy matching
    return _fuzzy_match(input_track, input_title_norm, input_artist_norm, library_index)


def _best_exact_match(
    input_track: PlaylistTrackInput, same_title_and_artist: list[LibraryTrack]
) -> LibraryTrack | None:
    """The library track with the playlist track's normalized title and artist, ranked by version note."""
    best: LibraryTrack | None = None
    best_rank = -1
    input_note_title = ""
    input_live = False
    for lib_track in same_title_and_artist:
        if best is None:
            input_note_title = normalize_title_with_note(input_track.title)
            input_live = has_live_note(input_track.title)
        rank = 2 * (lib_track.title_with_note == input_note_title) + (lib_track.is_live == input_live)
        if rank == 3:
            return lib_track
        if rank > best_rank:
            best, best_rank = lib_track, rank
    return best


def _fuzzy_match(
    input_track: PlaylistTrackInput,
    input_title_norm: str,
    input_artist_norm: str,
    index: _LibraryIndex,
) -> MatchResult:
    """Perform fuzzy matching when exact match fails.

    Uses token_sort_ratio which handles word reordering well.
    Combines title and artist scores for final ranking.

    Args:
        input_track: Original input track
        input_title_norm: Normalized input title
        input_artist_norm: Normalized input artist
        index: Index of the library tracks to search

    Returns:
        MatchResult - may be fuzzy, ambiguous, or not_found

    """
    candidates = index.candidates(input_title_norm, input_artist_norm)

    if not candidates:
        return MatchResult(
            input_track=input_track,
            status="not_found",
            confidence=0.0,
        )

    # Sort by score descending
    candidates.sort(key=lambda x: x[0], reverse=True)

    best_score, best_match = candidates[0]

    # Check if match is ambiguous (close scores with different tracks)
    alt_infos: list[MatchedFileInfo] = []
    if len(candidates) > 1:
        # If second best is within 5 points, it's ambiguous
        second_score = candidates[1][0]
        if best_score - second_score < 5:
            alt_infos = [_to_file_info(c[1]) for c in candidates[1:4]]

    # Determine status based on score
    if best_score >= FUZZY_HIGH_THRESHOLD:
        if alt_infos:
            return MatchResult(
                input_track=input_track,
                status="ambiguous",
                confidence=best_score / 100.0,
                matched_file=_to_file_info(best_match),
                alternatives=tuple(alt_infos),
            )
        return MatchResult(
            input_track=input_track,
            status="fuzzy",
            confidence=best_score / 100.0,
            matched_file=_to_file_info(best_match),
        )
    # Score between LOW and HIGH - ambiguous
    return MatchResult(
        input_track=input_track,
        status="ambiguous",
        confidence=best_score / 100.0,
        matched_file=_to_file_info(best_match),
        alternatives=tuple(alt_infos),
    )


def match_tracks(
    input_tracks: list[PlaylistTrackInput],
    library_tracks: list[LibraryTrack],
) -> list[MatchResult]:
    """Match multiple playlist tracks against library.

    Args:
        input_tracks: Tracks from streaming playlist
        library_tracks: All library tracks to search

    Returns:
        List of MatchResult in same order as input_tracks

    """
    library_index = _LibraryIndex(library_tracks)
    return [match_track(track, library_tracks, library_index=library_index) for track in input_tracks]
