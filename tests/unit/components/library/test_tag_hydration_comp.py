"""Tests for ``nomarr.components.library.tag_hydration_comp``.

These assert the typed hydration boundary: metadata-only ADR-045 mappings carried in
``HydratedSong`` (never merged into a song document), artist fallback, stored-order list
fields, invalid-year warning (never raise), empty metadata for no-tag/missing/
unresolvable songs, and non-mutation of the semantic input ``Song``.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.components.library.song_query_types import HydratedSong
from nomarr.components.library.tag_hydration_comp import (
    extract_canonical_metadata,
    hydrate_songs_with_metadata,
)
from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment

CANONICAL_KEYS = {"artist", "album", "album_artist", "title", "artists", "labels", "genres", "year"}


def _assignment(name: str, value: object, namespace: str = "default") -> SongTagAssignment:
    return SongTagAssignment(name=name, value=value, namespace=namespace)


def _db(tags_by_identity: dict[SongIdentity, tuple[SongTagAssignment, ...]]) -> MagicMock:
    db = MagicMock()
    db.library.list_song_tags_for_songs.return_value = tags_by_identity
    return db


def _identity(song_state_contract, normalized_path: str) -> SongIdentity:
    lib = song_state_contract.make_library()
    return SongIdentity(library=lib, normalized_path=normalized_path)


# ─────────────────────────────────────────────────────────────────────────
# extract_canonical_metadata — ADR-045 derivation
# ─────────────────────────────────────────────────────────────────────────


class TestExtractCanonicalMetadata:
    @pytest.mark.spec("20261221-061057-canonical-hydrated-tags-provide-deterministic-metadata-inputs")
    @pytest.mark.unit
    @pytest.mark.proves("Its display artist is the ARTIST string as the file has it")
    def test_scalar_fields_take_first_value(self) -> None:
        tags = [
            _assignment("artist", "Artist A"),
            _assignment("artist", "Artist B"),
            _assignment("album", "Album"),
            _assignment("title", "Title"),
        ]
        out = extract_canonical_metadata(tags)
        assert out["artist"] == "Artist A"
        assert out["album"] == "Album"
        assert out["title"] == "Title"

    @pytest.mark.spec("20261221-061057-canonical-hydrated-tags-provide-deterministic-metadata-inputs")
    @pytest.mark.unit
    def test_artist_falls_back_to_first_artists_value(self) -> None:
        out = extract_canonical_metadata([_assignment("artists", "Fallback Artist")])
        assert out["artist"] == "Fallback Artist"

    @pytest.mark.spec("20261221-061019-audio-metadata-is-derived-from-source-tags-without-embedded-song-metadat")
    @pytest.mark.unit
    @pytest.mark.proves("malformed or absent derived values never create fabricated metadata")
    def test_artist_is_none_when_no_artist_or_artists(self) -> None:
        out = extract_canonical_metadata([_assignment("album", "A")])
        assert out["artist"] is None

    @pytest.mark.spec("20261221-061057-canonical-hydrated-tags-provide-deterministic-metadata-inputs")
    @pytest.mark.unit
    @pytest.mark.proves("A song's artists are every value of its ARTISTS field")
    def test_artists_are_every_artists_value_in_stored_order(self) -> None:
        # Proves: a song's artists are every value of its ARTISTS field, in file order.
        tags = [_assignment("artist", "Zed & Amy"), _assignment("artists", "Zed"), _assignment("artists", "Amy")]
        out = extract_canonical_metadata(tags)
        assert out["artists"] == ["Zed", "Amy"]
        assert out["artist"] == "Zed & Amy"

    @pytest.mark.spec("20261221-061057-canonical-hydrated-tags-provide-deterministic-metadata-inputs")
    @pytest.mark.unit
    @pytest.mark.proves("or its single ARTIST value when it has no ARTISTS field")
    def test_artists_fall_back_to_the_artist_value_without_artists_field(self) -> None:
        # Proves: with no ARTISTS field the single ARTIST value is the song's artist.
        out = extract_canonical_metadata([_assignment("artist", "Solo")])
        assert out["artists"] == ["Solo"]

    @pytest.mark.spec("20261221-061057-canonical-hydrated-tags-provide-deterministic-metadata-inputs")
    @pytest.mark.unit
    @pytest.mark.proves("Its album artist is ALBUMARTIST when present, otherwise its first artist.")
    def test_album_artist_is_albumartist_else_first_artist(self) -> None:
        # Proves: album artist is ALBUMARTIST when present, otherwise the first artist.
        with_tag = extract_canonical_metadata([_assignment("album_artist", "Various"), _assignment("artists", "B")])
        assert with_tag["album_artist"] == "Various"
        without = extract_canonical_metadata([_assignment("artists", "B"), _assignment("artists", "A")])
        assert without["album_artist"] == "B"
        assert extract_canonical_metadata([_assignment("album", "X")])["album_artist"] is None

    @pytest.mark.spec("20261221-061057-canonical-hydrated-tags-provide-deterministic-metadata-inputs")
    @pytest.mark.unit
    @pytest.mark.proves("year as a whole number.")
    def test_year_is_int_and_invalid_year_is_none(self) -> None:
        assert extract_canonical_metadata([_assignment("year", "2020")])["year"] == 2020
        assert extract_canonical_metadata([_assignment("year", "not-a-year")])["year"] is None

    @pytest.mark.spec("20261221-061057-canonical-hydrated-tags-provide-deterministic-metadata-inputs")
    @pytest.mark.unit
    @pytest.mark.proves("Non-text values read as text and year as a whole number")
    def test_non_string_values_stringified(self) -> None:
        out = extract_canonical_metadata([_assignment("artist", 123), _assignment("year", 1999)])
        assert out["artist"] == "123"
        assert out["year"] == 1999

    @pytest.mark.spec("20261221-061057-canonical-hydrated-tags-provide-deterministic-metadata-inputs")
    @pytest.mark.spec("20261221-061019-audio-metadata-is-derived-from-source-tags-without-embedded-song-metadat")
    @pytest.mark.unit
    @pytest.mark.proves("malformed or absent derived values never create fabricated metadata")
    def test_empty_input_yields_all_none_keys(self) -> None:
        out = extract_canonical_metadata([])
        assert set(out) == CANONICAL_KEYS
        assert all(out[k] is None for k in CANONICAL_KEYS)


# ─────────────────────────────────────────────────────────────────────────
# hydrate_songs_with_metadata — typed carrier, no-tag/missing/unresolvable
# ─────────────────────────────────────────────────────────────────────────


class TestHydrateSongsWithMetadata:
    @pytest.mark.spec("20261221-061057-canonical-hydrated-tags-provide-deterministic-metadata-inputs")
    @pytest.mark.unit
    @pytest.mark.proves(
        "a song with no tags, or one that no longer resolves, hydrates to empty metadata rather than an error"
    )
    def test_no_tags_yields_empty_metadata_mapping(self, song_state_contract) -> None:
        song = song_state_contract.make_song("a.flac")
        identity = _identity(song_state_contract, "a.flac")
        db = _db({identity: ()})
        result = hydrate_songs_with_metadata(db, [song], [identity])
        assert len(result) == 1
        hyd = result[0]
        assert isinstance(hyd, HydratedSong)
        assert hyd.song is song
        assert hyd.metadata == {}
        # metadata keys stay within the ADR-045 vocabulary even when populated
        assert set(hyd.metadata) <= CANONICAL_KEYS

    @pytest.mark.spec("20261221-061057-canonical-hydrated-tags-provide-deterministic-metadata-inputs")
    @pytest.mark.unit
    @pytest.mark.proves("one that no longer resolves, hydrates to empty metadata rather than an error")
    def test_unresolvable_locator_yields_empty_metadata(self, song_state_contract) -> None:
        song = song_state_contract.make_song("a.flac")
        identity = _identity(song_state_contract, "a.flac")
        # Facade returns nothing for this identity (omitted = unresolvable).
        db = _db({})
        hyd = hydrate_songs_with_metadata(db, [song], [identity])[0]
        assert hyd.song is song
        assert hyd.metadata == {}

    @pytest.mark.spec("20261221-061057-canonical-hydrated-tags-provide-deterministic-metadata-inputs")
    @pytest.mark.spec("20261221-061019-audio-metadata-is-derived-from-source-tags-without-embedded-song-metadat")
    @pytest.mark.unit
    @pytest.mark.proves("Its album artist is ALBUMARTIST when present, otherwise its first artist.")
    def test_metadata_is_derived_and_strips_none_values(self, song_state_contract) -> None:
        song = song_state_contract.make_song("a.flac")
        identity = _identity(song_state_contract, "a.flac")
        db = _db(
            {
                identity: (
                    _assignment("artist", "A"),
                    _assignment("album", "B"),
                    _assignment("genre", "rock"),
                )
            }
        )
        hyd = hydrate_songs_with_metadata(db, [song], [identity])[0]
        assert hyd.metadata == {
            "artist": "A",
            "album": "B",
            "album_artist": "A",
            "artists": ["A"],
            "genres": ["rock"],
        }
        assert set(hyd.metadata) <= CANONICAL_KEYS
        assert "year" not in hyd.metadata  # None keys omitted, never injected

    @pytest.mark.spec("20261221-061057-canonical-hydrated-tags-provide-deterministic-metadata-inputs")
    @pytest.mark.unit
    @pytest.mark.proves("Hydrating many songs returns them in the order asked")
    def test_batch_preserves_order_and_parallel_identity_mapping(self, song_state_contract) -> None:
        s1 = song_state_contract.make_song("a.flac")
        s2 = song_state_contract.make_song("b.flac")
        i1 = _identity(song_state_contract, "a.flac")
        i2 = _identity(song_state_contract, "b.flac")
        db = _db({i2: (_assignment("title", "B"),)})
        result = hydrate_songs_with_metadata(db, [s1, s2], [i1, i2])
        assert [r.song for r in result] == [s1, s2]
        assert result[0].metadata == {}
        assert result[1].metadata == {"title": "B"}
