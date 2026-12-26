"""Tests for deterministic playlist track matching.

The matcher consumes semantic ``TrackSong`` carriers (never raw rows/dicts) and
projects a successful match to an opaque ``nom1`` SongLocator token at the
boundary. There is no generated integer handle, no ``from_db_row`` row seam, and
no path-to-ID conversion.
"""

from __future__ import annotations

import random

import pytest
from rapidfuzz import fuzz

from nomarr.components.library.song_query_types import TrackSong
from nomarr.components.playlist_import.track_matcher_comp import (
    FUZZY_HIGH_THRESHOLD,
    FUZZY_LOW_THRESHOLD,
    LibraryTrack,
    _to_file_info,
    match_track,
    match_tracks,
)
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_dataclass import Song
from nomarr.helpers.dto.playlist_import_dto import MatchResult, PlaylistTrackInput
from nomarr.helpers.song_locator_codec import encode_song_locator

_LIBRARY = LibraryIdentity(
    library_uuid="123e4567-e89b-42d3-a456-426614174000",
    name="test-lib",
    root_path="/music",
)


def _song(normalized_path: str) -> Song:
    """Build a semantic ``Song`` fixture (no persistence row/id)."""
    return Song(
        path=f"/music/{normalized_path}",
        normalized_path=normalized_path,
        file_size=1,
        modified_time=1,
        duration_seconds=None,
        chromaprint=None,
        needs_tagging=False,
        tagged=True,
        calibration_hash=None,
        write_claimed_by=None,
        last_tagged_at=None,
        scanned_at=None,
        created_at=1,
    )


def _library_track(
    *,
    normalized_path: str,
    title: str,
    artist: str,
    album: str | None = None,
    isrc: str | None = None,
) -> LibraryTrack:
    """Build a semantic ``LibraryTrack`` from a typed ``TrackSong`` carrier."""
    metadata: dict[str, object] = {"title": title, "artist": artist}
    if album is not None:
        metadata["album"] = album
    track = TrackSong(song=_song(normalized_path), metadata=metadata, isrc=isrc)
    locator = SongIdentity(library=_LIBRARY, normalized_path=normalized_path)
    return LibraryTrack.from_track_song(locator, track)


@pytest.mark.spec("20261223-054122-a-playlist-track-s-recording-id-matches-the-library-song-with-the-same-r")
@pytest.mark.proves("then ISRC, then exact title and artist")
def test_isrc_match_precedes_metadata_match() -> None:
    playlist_track = PlaylistTrackInput(title="Wrong title", artist="Wrong artist", isrc="usrc17607839")
    library_track = _library_track(
        normalized_path="song.flac",
        title="Different title",
        artist="Different artist",
        isrc="USRC17607839",
    )

    result = match_track(playlist_track, [library_track])

    assert result.status == "exact_isrc"
    assert result.confidence == 1.0
    assert result.matched_file is not None
    assert result.matched_file.file_id == encode_song_locator(library_track.song_identity)
    assert result.matched_file.file_id.startswith("nom1")
    assert result.matched_file.path == "/music/song.flac"


@pytest.mark.spec("20261223-054122-a-playlist-track-s-recording-id-matches-the-library-song-with-the-same-r")
@pytest.mark.proves("then exact title and artist")
def test_exact_metadata_match_projects_opaque_token() -> None:
    playlist_track = PlaylistTrackInput(title="Song Title", artist="Some Artist")
    library_track = _library_track(
        normalized_path="dir/song.flac",
        title="Song Title",
        artist="Some Artist",
        album="Album",
    )

    result = match_track(playlist_track, [library_track])

    assert result.status == "exact_metadata"
    assert result.matched_file is not None
    assert result.matched_file.file_id == encode_song_locator(library_track.song_identity)
    assert result.matched_file.title == "Song Title"
    assert result.matched_file.artist == "Some Artist"
    assert result.matched_file.album == "Album"


@pytest.mark.spec("20261223-054122-a-playlist-track-s-recording-id-matches-the-library-song-with-the-same-r")
@pytest.mark.proves("then a scored fuzzy match")
def test_fuzzy_match_without_integer_identity() -> None:
    playlist_track = PlaylistTrackInput(title="Song Titl", artist="Some Artst")
    library_track = _library_track(normalized_path="song.flac", title="Song Title", artist="Some Artist")

    result = match_track(playlist_track, [library_track])

    assert result.status in {"fuzzy", "ambiguous"}
    assert result.matched_file is not None
    assert result.matched_file.file_id == encode_song_locator(library_track.song_identity)


@pytest.mark.spec("20261225-230643-doubtful-matches-of-an-imported-playlist-are-shown-for-review")
@pytest.mark.proves("Ambiguous and missing tracks stay visible for review")
def test_no_match_has_no_file_info() -> None:
    playlist_track = PlaylistTrackInput(title="Unrelated", artist="Nobody")
    library_track = _library_track(normalized_path="song.flac", title="Song Title", artist="Some Artist")

    result = match_track(playlist_track, [library_track])

    assert result.status == "not_found"
    assert result.matched_file is None
    assert result.confidence == 0.0


class TestRecordingIdMatch:
    REC = "b9ad642e-b012-41c7-b72a-42cf4911f9ff"

    def _tracks(self) -> list[LibraryTrack]:
        mk = lambda path, title, rec, isrc=None: LibraryTrack.from_track_song(  # noqa: E731
            SongIdentity(library=_LIBRARY, normalized_path=path),
            TrackSong(song=_song(path), metadata={"title": title, "artist": "A"}, isrc=isrc, recording_id=rec),
        )
        return [mk("other.flac", "Title Match", None, isrc="US1"), mk("rec.flac", "Different Title", self.REC.upper())]

    @pytest.mark.spec("20261223-054122-a-playlist-track-s-recording-id-matches-the-library-song-with-the-same-r")
    @pytest.mark.proves("matched by its MusicBrainz recording ID, then ISRC")
    def test_recording_id_wins_over_isrc_and_title(self) -> None:
        track = PlaylistTrackInput(title="Title Match", artist="A", isrc="US1", recording_id=self.REC)
        result = match_track(track, self._tracks())
        assert result.status == "exact_recording"
        assert result.confidence == 1.0
        assert result.matched_file is not None
        assert result.matched_file.path.endswith("rec.flac")

    @pytest.mark.spec("20261223-054122-a-playlist-track-s-recording-id-matches-the-library-song-with-the-same-r")
    @pytest.mark.proves("or whose ID no song carries, falls through to the next rule")
    def test_unknown_recording_id_falls_through_to_isrc(self) -> None:
        track = PlaylistTrackInput(
            title="x", artist="y", isrc="US1", recording_id="c0ffee00-1111-4222-8333-444455556666"
        )
        assert match_track(track, self._tracks()).status == "exact_isrc"

    @pytest.mark.spec("20261223-054122-a-playlist-track-s-recording-id-matches-the-library-song-with-the-same-r")
    @pytest.mark.proves("A track without an ID, or whose ID no song carries, falls through to the next rule")
    def test_no_recording_id_changes_nothing(self) -> None:
        track = PlaylistTrackInput(title="Title Match", artist="A")
        assert match_track(track, self._tracks()).status == "exact_metadata"


@pytest.mark.spec("20261223-054122-a-playlist-track-s-recording-id-matches-the-library-song-with-the-same-r")
@pytest.mark.proves("the song with the same note as the playlist's track is taken, whatever order the songs come in")
@pytest.mark.parametrize("studio_first", [True, False])
@pytest.mark.parametrize(
    ("wanted_title", "expected_path"),
    [("Example (Live)", "live.flac"), ("Example", "studio.flac"), ("Example (Live at Wembley)", "live.flac")],
)
def test_same_version_note_wins_in_any_library_order(studio_first: bool, wanted_title: str, expected_path: str) -> None:
    studio = _library_track(normalized_path="studio.flac", title="Example", artist="Band")
    live = _library_track(normalized_path="live.flac", title="Example (Live)", artist="Band")
    library = [studio, live] if studio_first else [live, studio]

    result = match_track(PlaylistTrackInput(title=wanted_title, artist="Band"), library)

    assert result.status == "exact_metadata"
    assert result.matched_file is not None
    assert result.matched_file.path == f"/music/{expected_path}"


def _scanned_every_song(track: PlaylistTrackInput, library: list[LibraryTrack]) -> MatchResult:
    """Every tier as it was: each one walked the whole library, the fuzzy tier scoring every song in full."""
    from nomarr.components.playlist_import.metadata_normalizer_comp import (
        has_live_note,
        normalize_artist,
        normalize_title,
        normalize_title_with_note,
    )

    if track.recording_id:
        for lib_track in library:
            if lib_track.recording_id and lib_track.recording_id.lower() == track.recording_id.lower():
                return MatchResult(
                    input_track=track,
                    status="exact_recording",
                    confidence=1.0,
                    matched_file=_to_file_info(lib_track),
                )
    if track.isrc:
        for lib_track in library:
            if lib_track.isrc and lib_track.isrc.upper() == track.isrc.upper():
                return MatchResult(
                    input_track=track, status="exact_isrc", confidence=1.0, matched_file=_to_file_info(lib_track)
                )
    title, artist = normalize_title(track.title), normalize_artist(track.artist)
    same = [t for t in library if t.normalized_title == title and t.normalized_artist == artist]
    if same:
        note, live = normalize_title_with_note(track.title), has_live_note(track.title)
        ranks = [2 * (t.title_with_note == note) + (t.is_live == live) for t in same]
        best = same[ranks.index(max(ranks))]  # the first of the best rank, as the walk took it
        return MatchResult(
            input_track=track, status="exact_metadata", confidence=0.95, matched_file=_to_file_info(best)
        )
    scored = []
    for lib_track in library:
        title_score = fuzz.token_sort_ratio(title, lib_track.normalized_title)
        artist_score = fuzz.token_sort_ratio(artist, lib_track.normalized_artist)
        combined = (title_score * 0.7) + (artist_score * 0.3)
        if combined >= FUZZY_LOW_THRESHOLD:
            scored.append((combined, lib_track))
    if not scored:
        return MatchResult(input_track=track, status="not_found", confidence=0.0)
    scored.sort(key=lambda x: x[0], reverse=True)
    best_score, best = scored[0]
    alternatives = ()
    if len(scored) > 1 and best_score - scored[1][0] < 5:
        alternatives = tuple(_to_file_info(c[1]) for c in scored[1:4])
    if best_score >= FUZZY_HIGH_THRESHOLD and not alternatives:
        return MatchResult(
            input_track=track, status="fuzzy", confidence=best_score / 100.0, matched_file=_to_file_info(best)
        )
    return MatchResult(
        input_track=track,
        status="ambiguous",
        confidence=best_score / 100.0,
        matched_file=_to_file_info(best),
        alternatives=alternatives,
    )


@pytest.mark.spec("20261223-054122-a-playlist-track-s-recording-id-matches-the-library-song-with-the-same-r")
@pytest.mark.proves(
    "A track is matched by its MusicBrainz recording ID, then ISRC, then exact title and artist, then a scored fuzzy match."
)
def test_matching_gives_the_matches_of_walking_every_song_for_every_tier() -> None:
    rng = random.Random(11)
    words = ["love", "night", "blue", "heart", "fire", "dance", "me", "the", "of", "rain", "strangers", "daft", "punk"]
    words += ["\u00e9t\u00e9", "\u6771\u4eac", "caf\u00e9", "x", "", "(live)", "(Live at Home)", "(Remastered)"]

    def phrase() -> str:
        return rng.choice(["", "\u3000", " ", "\u00a0"]).join(rng.choice(words) for _ in range(rng.randint(0, 4)))

    library = []
    for number in range(400):
        track = _library_track(
            normalized_path=f"{number}.flac",
            title=phrase(),
            artist=phrase(),
            isrc=f"us{number % 90:05d}" if number % 3 == 0 else None,
        )
        library.append(track)
    library += [
        _library_track(normalized_path=f"dup{number}.flac", title="blue night", artist="daft") for number in range(3)
    ]

    def disturb(text: str) -> str:
        parts = text.split()
        rng.shuffle(parts)
        if parts and rng.random() < 0.5:
            parts[rng.randrange(len(parts))] += rng.choice("sxe")
        if len(parts) > 1 and rng.random() < 0.3:
            parts.pop()
        return " ".join(parts)

    playlist = [PlaylistTrackInput(title=phrase(), artist=phrase()) for _ in range(100)]
    playlist.extend(
        PlaylistTrackInput(title=disturb(t.title), artist=disturb(t.artist)) for t in rng.sample(library, 150)
    )
    # exact titles, some with an ISRC the library holds
    playlist.extend(
        PlaylistTrackInput(title=t.title, artist=t.artist, isrc=rng.choice([None, f"US{rng.randrange(90):05d}"]))
        for t in rng.sample(library, 60)
    )
    playlist.append(PlaylistTrackInput(title="x", artist="y", recording_id="b9ad642e-b012-41c7-b72a-42cf4911f9ff"))

    results = match_tracks(playlist, library)

    for track, result in zip(playlist, results, strict=True):
        assert result == _scanned_every_song(track, library)
    assert {result.status for result in results} == {
        "exact_isrc",
        "exact_metadata",
        "fuzzy",
        "ambiguous",
        "not_found",
    }  # the tracks reach every tier
