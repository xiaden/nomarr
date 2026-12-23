"""Tests for ``nomarr.facades.navidrome`` playlist generation."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

# MisconfiguredError import removed per ADR-036 (library_key no longer checked)
from nomarr.facades.navidrome import NavidromeConfig, NavidromeFacade
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dto import NavidromeGeneratePlaylistsResult
from nomarr.helpers.song_locator_codec import encode_song_locator


def _make_service(config_values: dict[str, object] | None = None) -> tuple[NavidromeFacade, MagicMock]:
    """Build a NavidromeFacade with a configurable config-service mock."""
    values = config_values or {}
    config_service = MagicMock()
    config_service.get.side_effect = lambda key, default=None: values.get(key, default)

    service = NavidromeFacade(
        db=MagicMock(),
        cfg=NavidromeConfig(namespace="nom"),
        config_service=config_service,
    )
    return service, config_service


def _playlist_entry() -> dict[str, object]:
    """Return a representative personal playlist entry."""
    return {
        "playlist_type": "familiar",
        "playlist_name": "Familiar Favorites",
        "file_ids": [
            1,
            f"{'songs'}/track-2",
        ],
    }


@pytest.mark.unit
@pytest.mark.mocked
class TestNavidromeServiceGeneratePlaylists:
    """Tests for ``NavidromeFacade.generate_playlists``."""

    @pytest.mark.spec("20261221-073412-with-no-taste-profile-no-personal-playlists-are-generated-and-playlists-")
    def test_generate_playlists_returns_no_data_when_workflow_returns_empty(self) -> None:
        """Empty workflow results should map to the no-data DTO variant."""
        service, _ = _make_service({"library_key": "lib-main"})

        with patch(
            "nomarr.facades.navidrome.generate_playlists",
            return_value=[],
        ):
            result = service.generate_playlists("user-1", top_plays=[], enabled_types=["familiar"])

        assert isinstance(result, NavidromeGeneratePlaylistsResult)
        assert result.status == "no_data"
        assert result.message == "No taste profile or no playlists generated"
        assert result.playlists == []

    @pytest.mark.spec("20261221-061020-personal-playlists-search-every-taste-cluster-and-interleave-results-by-")
    def test_generate_playlists_caps_max_genre_playlists_at_25(self) -> None:
        """Explicit overrides above the endpoint ceiling should be clamped before workflow dispatch."""
        service, _ = _make_service({"library_key": "lib-main"})

        with patch(
            "nomarr.facades.navidrome.generate_playlists",
            return_value=[_playlist_entry()],
        ) as mock_generate:
            service.generate_playlists("user-1", top_plays=[], max_genre_playlists=30, enabled_types=["genre"])

        assert mock_generate.call_args.kwargs["max_genre_playlists"] == 25


@pytest.mark.unit
@pytest.mark.mocked
class TestNavidromeServiceDescriptorResolution:
    """Tests for ``NavidromeFacade.resolve_files_to_descriptors``."""

    _UUID = "6313b0d3-d270-47a8-9e0d-21e8255107e3"

    @staticmethod
    def _token(path: str = "songs/a.mp3") -> str:
        return encode_song_locator(
            SongIdentity(
                library=LibraryIdentity(library_uuid=TestNavidromeServiceDescriptorResolution._UUID),
                normalized_path=path,
            )
        )

    @staticmethod
    def _configure_library(service: NavidromeFacade, *, present: bool = True) -> None:
        service._db.library.get_library_by_uuid.return_value = (
            Library(name="Music", root_path="/music", library_uuid=TestNavidromeServiceDescriptorResolution._UUID)
            if present
            else None
        )

    @staticmethod
    def _descriptor() -> dict[str, object]:
        return {
            "title": "Song A",
            "artist": "Artist A",
            "album": "Album A",
            "album_artist": "",
            "duration_ms": None,
            "track_number": None,
            "disc_number": None,
            "year": None,
            "nomarr_file_key": "track-1",
        }

    @pytest.mark.spec("20261221-061057-nomarr-s-navidrome-api-exchanges-portable-track-descriptors-never-databa")
    def test_resolve_files_to_descriptors_returns_descriptor_map(self) -> None:
        service, _ = _make_service()
        self._configure_library(service)
        token = self._token()
        descriptor = self._descriptor()

        def build(_db: object, locators: list[SongIdentity]) -> dict[SongIdentity, object]:
            return dict.fromkeys(locators, descriptor)

        with patch("nomarr.facades.navidrome.descriptors_for_locators", side_effect=build) as mock_build:
            result = service.resolve_files_to_descriptors([token])

        assert result.descriptors == {token: descriptor}
        assert (result.missing_songs, result.refused_songs) == (0, 0)
        mock_build.assert_called_once()
        (resolved_locator,) = mock_build.call_args.args[1]
        assert resolved_locator.normalized_path == "songs/a.mp3"

    @pytest.mark.spec("20261221-073412-resolving-locator-tokens-back-to-descriptors-skips-malformed-tokens-and-")
    def test_resolve_files_to_descriptors_counts_malformed_tokens_as_refused(self) -> None:
        """Spec: a malformed token resolves to no descriptor and is counted in refused_songs."""
        service, _ = _make_service()
        self._configure_library(service)

        with patch("nomarr.facades.navidrome.descriptors_for_locators") as mock_build:
            result = service.resolve_files_to_descriptors(["not-a-valid-token"])

        assert result.descriptors == {}
        assert (result.missing_songs, result.refused_songs) == (0, 1)
        mock_build.assert_not_called()

    @pytest.mark.spec("20261221-073412-resolving-locator-tokens-back-to-descriptors-skips-malformed-tokens-and-")
    def test_resolve_files_to_descriptors_counts_unknown_library_as_missing(self) -> None:
        """Spec: a well-formed token naming no library is counted in missing_songs."""
        service, _ = _make_service()
        self._configure_library(service, present=False)

        with patch("nomarr.facades.navidrome.descriptors_for_locators") as mock_build:
            result = service.resolve_files_to_descriptors([self._token()])

        assert result.descriptors == {}
        assert (result.missing_songs, result.refused_songs) == (1, 0)
        mock_build.assert_not_called()

    @pytest.mark.spec("20261221-073412-resolving-locator-tokens-back-to-descriptors-skips-malformed-tokens-and-")
    def test_resolve_files_to_descriptors_counts_unknown_song_as_missing(self) -> None:
        """Spec: a well-formed token whose song is gone is counted in missing_songs."""
        service, _ = _make_service()
        self._configure_library(service)

        with patch("nomarr.facades.navidrome.descriptors_for_locators", return_value={}):
            result = service.resolve_files_to_descriptors([self._token()])

        assert result.descriptors == {}
        assert (result.missing_songs, result.refused_songs) == (1, 0)

    @pytest.mark.spec("20261221-073412-resolving-locator-tokens-back-to-descriptors-skips-malformed-tokens-and-")
    def test_resolve_files_to_descriptors_propagates_descriptor_errors(self) -> None:
        service, _ = _make_service()
        self._configure_library(service)

        with (
            patch(
                "nomarr.facades.navidrome.descriptors_for_locators",
                side_effect=RuntimeError("query failed"),
            ),
            pytest.raises(RuntimeError, match="query failed"),
        ):
            service.resolve_files_to_descriptors([self._token()])
