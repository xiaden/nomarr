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

    @pytest.mark.spec("20261221-101950-a-request-that-cannot-be-served-because-something-it-needs-is-missing-is")
    @pytest.mark.proves("a response whose own readiness field says it is not ready")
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

    @pytest.mark.spec("20261221-101950-a-refused-or-failed-write-changes-nothing")
    @pytest.mark.proves("No failure is silent")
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
