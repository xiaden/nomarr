from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.facades.navidrome import DescriptorResolution
from nomarr.helpers.constants import PLAYLIST_TOP_PLAYS
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dto import NavidromeGeneratePlaylistsResult
from nomarr.helpers.exceptions import MisconfiguredError
from nomarr.helpers.song_locator_codec import encode_song_locator
from nomarr.interfaces.api.auth import verify_navidrome_access
from nomarr.interfaces.api.v1.navidrome_v1_if import router as navidrome_router
from nomarr.interfaces.api.web.dependencies import get_navidrome_service

if TYPE_CHECKING:
    from collections.abc import Iterator

# Canonical opaque ``nom1`` SongLocator token used on the v1 wire.
_TOKEN = encode_song_locator(
    SongIdentity(
        library=LibraryIdentity(library_uuid="123e4567-e89b-42d3-a456-426614174000"),
        normalized_path="track-1.flac",
    ),
)


_PLAY = {"track": {"title": "Song A", "artist": "Artist A"}, "playcount": 5, "last_played": 100}


def _generate_body(**overrides: object) -> dict[str, object]:
    """A valid playlist/generate request body, with *overrides* applied."""
    return {"user_id": "user-1", "playlist_type": "familiar", "plays": [_PLAY], **overrides}


@pytest.fixture
def mock_navidrome_service() -> MagicMock:
    service = MagicMock()
    # Every play resolves to the canonical token unless a test says otherwise.
    service.resolve_descriptors_to_tokens.side_effect = lambda descriptors: [_TOKEN] * len(descriptors)
    return service


@pytest.fixture
def app(mock_navidrome_service: MagicMock) -> Iterator[FastAPI]:
    test_app = FastAPI()
    test_app.include_router(navidrome_router, prefix="/api")

    async def allow_key() -> None:
        return None

    test_app.dependency_overrides[verify_navidrome_access] = allow_key
    test_app.dependency_overrides[get_navidrome_service] = lambda: mock_navidrome_service

    yield test_app

    test_app.dependency_overrides.clear()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.mark.integration
@pytest.mark.mocked
class TestSimilarTracksEndpoint:
    @pytest.mark.spec("20261221-061057-nomarr-s-navidrome-api-exchanges-portable-track-descriptors-never-databa")
    def test_success_returns_descriptor_payload(
        self,
        client: TestClient,
        mock_navidrome_service: MagicMock,
    ) -> None:
        mock_navidrome_service.get_similar_tracks.return_value = [
            {
                "title": "Song A",
                "artist": "Artist A",
                "album": "Album A",
                "album_artist": "Album Artist A",
                "duration_ms": 201000,
                "track_number": 4,
                "disc_number": 1,
                "year": 2024,
                "nomarr_file_key": "abc123",
                "score": 0.91,
            }
        ]

        response = client.post(
            "/api/v1/navidrome/similar-track",
            json={
                "seed": {
                    "title": "Seed",
                    "artist": "Artist",
                    "album": "Album",
                },
                "count": 10,
            },
        )

        assert response.status_code == 200
        assert response.json() == {
            "songs": [
                {
                    "title": "Song A",
                    "artist": "Artist A",
                    "album": "Album A",
                    "album_artist": "Album Artist A",
                    "duration_ms": 201000,
                    "track_number": 4,
                    "disc_number": 1,
                    "year": 2024,
                    "nomarr_file_key": "abc123",
                    "score": 0.91,
                }
            ]
        }
        mock_navidrome_service.get_similar_tracks.assert_called_once_with(
            seed_descriptor={
                "title": "Seed",
                "artist": "Artist",
                "album": "Album",
                "album_artist": "",
                "duration_ms": None,
                "track_number": None,
                "disc_number": None,
                "year": None,
                "nomarr_file_key": None,
            },
            count=10,
            backbone_id="effnet",
            seasonal_songs="exclude",
        )
        mock_navidrome_service.resolve_files_to_nd.assert_not_called()
        mock_navidrome_service.sync_navidrome.assert_not_called()

    @pytest.mark.spec("20261221-073412-a-similar-tracks-request-is-refused-when-the-seed-does-not-resolve-or-ha")
    def test_seed_unresolved_returns_404(
        self,
        client: TestClient,
        mock_navidrome_service: MagicMock,
    ) -> None:
        mock_navidrome_service.get_similar_tracks.side_effect = ValueError("Seed descriptor could not be resolved")

        response = client.post(
            "/api/v1/navidrome/similar-track",
            json={
                "seed": {
                    "title": "Seed",
                    "artist": "Artist",
                }
            },
        )

        assert response.status_code == 404
        assert response.json() == {"detail": "Seed descriptor could not be resolved"}


@pytest.mark.integration
@pytest.mark.mocked
class TestGeneratePlaylistsEndpoint:
    @pytest.mark.spec("20261221-073412-a-misconfigured-navidrome-api-user-answers-422-instead-of-empty-playlist")
    def test_misconfigured_error_returns_422(
        self,
        client: TestClient,
        mock_navidrome_service: MagicMock,
    ) -> None:
        mock_navidrome_service.generate_playlists.side_effect = MisconfiguredError(
            "library_key not configured",
        )

        response = client.post(
            "/api/v1/navidrome/playlist/generate",
            json=_generate_body(),
        )

        assert response.status_code == 422
        assert response.json() == {
            "detail": {
                "status": "misconfigured",
                "message": "library_key not configured",
            },
        }

    @pytest.mark.spec("20261221-073412-with-no-taste-profile-no-personal-playlists-are-generated-and-playlists-")
    def test_no_data_result_returns_200_with_empty_playlists(
        self,
        client: TestClient,
        mock_navidrome_service: MagicMock,
    ) -> None:
        mock_navidrome_service.generate_playlists.return_value = NavidromeGeneratePlaylistsResult(
            status="no_data",
            message="No taste profile or no playlists generated",
            playlists=[],
        )

        response = client.post(
            "/api/v1/navidrome/playlist/generate",
            json=_generate_body(),
        )

        assert response.status_code == 200
        assert response.json() == {
            "status": "no_data",
            "message": "No taste profile or no playlists generated",
            "missing_songs": 0,
            "playlists": [],
        }

    @pytest.mark.spec("20261221-061057-nomarr-s-navidrome-api-exchanges-portable-track-descriptors-never-databa")
    def test_success_returns_playlists_with_descriptors(
        self,
        client: TestClient,
        mock_navidrome_service: MagicMock,
    ) -> None:
        mock_navidrome_service.generate_playlists.return_value = NavidromeGeneratePlaylistsResult(
            status="ok",
            message="",
            playlists=[
                {
                    "playlist_type": "familiar",
                    "playlist_name": "Familiar Favorites",
                    "file_ids": [f"{'songs'}/track-1"],
                },
            ],
        )
        mock_navidrome_service.resolve_files_to_descriptors.return_value = DescriptorResolution(
            missing_songs=0,
            refused_songs=0,
            descriptors={
                f"{'songs'}/track-1": {
                    "title": "Song A",
                    "artist": "Artist A",
                    "album": "Album A",
                    "album_artist": "Album Artist A",
                    "duration_ms": 201000,
                    "track_number": 3,
                    "disc_number": 1,
                    "year": 2024,
                    "nomarr_file_key": "track-1",
                },
            },
        )

        response = client.post(
            "/api/v1/navidrome/playlist/generate",
            json=_generate_body(),
        )

        assert response.status_code == 200
        assert response.json() == {
            "status": "ok",
            "message": "",
            "missing_songs": 0,
            "playlists": [
                {
                    "playlist_type": "familiar",
                    "playlist_name": "Familiar Favorites",
                    "songs": [
                        {
                            "title": "Song A",
                            "artist": "Artist A",
                            "album": "Album A",
                            "album_artist": "Album Artist A",
                            "duration_ms": 201000,
                            "track_number": 3,
                            "disc_number": 1,
                            "year": 2024,
                            "nomarr_file_key": "track-1",
                        }
                    ],
                    "track_count": 1,
                },
            ],
        }
        mock_navidrome_service.resolve_files_to_descriptors.assert_called_once_with(
            [f"{'songs'}/track-1"],
        )
        mock_navidrome_service.resolve_files_to_nd.assert_not_called()
        # The resolved opaque nom1 token must reach the service
        # unchanged, never coerced to a generated integer identity.
        top_plays = mock_navidrome_service.generate_playlists.call_args.kwargs["top_plays"]
        assert top_plays[0]["file_id"] == _TOKEN
        assert isinstance(top_plays[0]["file_id"], str)

    @pytest.mark.spec("20261221-073412-a-misconfigured-navidrome-api-user-answers-422-instead-of-empty-playlist")
    def test_misconfigured_status_on_result_returns_422(
        self,
        client: TestClient,
        mock_navidrome_service: MagicMock,
    ) -> None:
        mock_navidrome_service.generate_playlists.return_value = NavidromeGeneratePlaylistsResult(
            status="misconfigured",
            message="some config error",
            playlists=[],
        )

        response = client.post(
            "/api/v1/navidrome/playlist/generate",
            json=_generate_body(),
        )

        assert response.status_code == 422
        assert response.json() == {
            "detail": {
                "status": "misconfigured",
                "message": "some config error",
            },
        }

    @pytest.mark.spec("20261221-073412-descriptor-plays-are-resolved-to-locator-tokens-in-one-batch-dropping-un")
    def test_partial_descriptor_resolution_skips_unresolved_files(
        self,
        client: TestClient,
        mock_navidrome_service: MagicMock,
    ) -> None:
        mock_navidrome_service.generate_playlists.return_value = NavidromeGeneratePlaylistsResult(
            status="ok",
            message="",
            playlists=[
                {
                    "playlist_type": "familiar",
                    "playlist_name": "Familiar Favorites",
                    "file_ids": [
                        f"{'songs'}/track-1",
                        f"{'songs'}/missing",
                    ],
                },
            ],
        )
        mock_navidrome_service.resolve_files_to_descriptors.return_value = DescriptorResolution(
            missing_songs=0,
            refused_songs=0,
            descriptors={
                f"{'songs'}/track-1": {
                    "title": "Song A",
                    "artist": "Artist A",
                    "album": "Album A",
                    "album_artist": "",
                    "duration_ms": None,
                    "track_number": None,
                    "disc_number": None,
                    "year": None,
                    "nomarr_file_key": "track-1",
                },
            },
        )

        response = client.post(
            "/api/v1/navidrome/playlist/generate",
            json=_generate_body(),
        )

        assert response.status_code == 200
        assert response.json()["playlists"][0]["track_count"] == 1
        assert len(response.json()["playlists"][0]["songs"]) == 1

    # Proves: plays resolve to song tokens in one batch, in request order, and are not re-sorted.
    @pytest.mark.spec("20261221-073412-descriptor-plays-are-resolved-to-locator-tokens-in-one-batch-dropping-un")
    def test_plays_are_resolved_in_one_batch_in_request_order(
        self,
        client: TestClient,
        mock_navidrome_service: MagicMock,
    ) -> None:
        mock_navidrome_service.generate_playlists.return_value = NavidromeGeneratePlaylistsResult(
            status="no_data", message="", playlists=[]
        )
        plays = [
            {"track": {"title": "Low", "artist": "A", "duration_ms": 1000}, "playcount": 3, "last_played": 9},
            {"track": {"title": "High", "artist": "B"}, "playcount": 40, "last_played": 5},
        ]

        response = client.post("/api/v1/navidrome/playlist/generate", json=_generate_body(plays=plays))

        assert response.status_code == 200
        assert mock_navidrome_service.resolve_descriptors_to_tokens.call_count == 1
        sent = mock_navidrome_service.resolve_descriptors_to_tokens.call_args.args[0]
        assert [d["title"] for d in sent] == ["Low", "High"]
        assert sent[0]["duration_ms"] == 1000
        kwargs = mock_navidrome_service.generate_playlists.call_args.kwargs
        # last_played arrives in Unix seconds; the workflows weigh recency in ms.
        assert kwargs["top_plays"] == [
            {"file_id": _TOKEN, "playcount": 3, "last_played": 9000},
            {"file_id": _TOKEN, "playcount": 40, "last_played": 5000},
        ]
        assert kwargs["enabled_types"] == ["familiar"]

    # Proves: plays that match no song are counted in missing_songs and not passed to the workflow.
    @pytest.mark.spec("20261221-073412-descriptor-plays-are-resolved-to-locator-tokens-in-one-batch-dropping-un")
    @pytest.mark.spec("20261221-173300-every-operation-that-changes-data-reports-what-it-changed")
    def test_unmatched_plays_are_counted_as_missing_songs(
        self,
        client: TestClient,
        mock_navidrome_service: MagicMock,
    ) -> None:
        mock_navidrome_service.generate_playlists.return_value = NavidromeGeneratePlaylistsResult(
            status="no_data", message="", playlists=[]
        )
        mock_navidrome_service.resolve_descriptors_to_tokens.side_effect = lambda ds: [
            _TOKEN if d["title"] == "Known" else None for d in ds
        ]
        plays = [
            {"track": {"title": "Known", "artist": "A"}, "playcount": 4, "last_played": 9},
            {"track": {"title": "Unknown", "artist": "B"}, "playcount": 3, "last_played": 8},
            {"track": {"title": "Other", "artist": "C"}, "playcount": 3, "last_played": 7},
        ]

        response = client.post("/api/v1/navidrome/playlist/generate", json=_generate_body(plays=plays))

        assert response.status_code == 200
        assert response.json()["missing_songs"] == 2
        assert len(mock_navidrome_service.generate_playlists.call_args.kwargs["top_plays"]) == 1

    # Proves: missing_songs is always present, 0 included (on the success path too).
    @pytest.mark.spec("20261221-173300-every-operation-that-changes-data-reports-what-it-changed")
    def test_missing_songs_is_zero_when_every_play_matches(
        self,
        client: TestClient,
        mock_navidrome_service: MagicMock,
    ) -> None:
        mock_navidrome_service.generate_playlists.return_value = NavidromeGeneratePlaylistsResult(
            status="ok",
            message="",
            playlists=[{"playlist_type": "familiar", "playlist_name": "F", "file_ids": []}],
        )

        response = client.post("/api/v1/navidrome/playlist/generate", json=_generate_body())

        assert response.status_code == 200
        assert response.json()["missing_songs"] == 0

    # Proves: the plugin sends descriptors only; the removed file_id input is refused, not ignored.
    @pytest.mark.spec("20261221-061019-navidrome-data-remains-owned-by-the-plugin-and-crosses-nomarr-only-as-re")
    def test_file_id_play_is_rejected(self, client: TestClient, mock_navidrome_service: MagicMock) -> None:
        play = {"file_id": _TOKEN, "track": _PLAY["track"], "playcount": 5, "last_played": 1}

        response = client.post("/api/v1/navidrome/playlist/generate", json=_generate_body(plays=[play]))

        assert response.status_code == 422
        mock_navidrome_service.generate_playlists.assert_not_called()

    # Proves: nomarr receives only the fields it uses (no year, no nomarr_file_key on a played track).
    @pytest.mark.spec("20261221-061019-navidrome-data-remains-owned-by-the-plugin-and-crosses-nomarr-only-as-re")
    def test_played_track_with_unused_fields_is_rejected(self, client: TestClient) -> None:
        play = {**_PLAY, "track": {**_PLAY["track"], "year": 2020}}

        response = client.post("/api/v1/navidrome/playlist/generate", json=_generate_body(plays=[play]))

        assert response.status_code == 422

    # Proves: a play with no plays is refused.
    @pytest.mark.spec("20261221-073412-descriptor-plays-are-resolved-to-locator-tokens-in-one-batch-dropping-un")
    def test_playcount_zero_is_rejected(self, client: TestClient) -> None:
        response = client.post(
            "/api/v1/navidrome/playlist/generate",
            json=_generate_body(plays=[{**_PLAY, "playcount": 0}]),
        )

        assert response.status_code == 422

    # Proves: a play played once is accepted.
    @pytest.mark.spec("20261221-073412-descriptor-plays-are-resolved-to-locator-tokens-in-one-batch-dropping-un")
    def test_playcount_of_one_is_accepted(self, client: TestClient, mock_navidrome_service: MagicMock) -> None:
        mock_navidrome_service.generate_playlists.return_value = NavidromeGeneratePlaylistsResult(
            status="no_data", message="", playlists=[]
        )
        response = client.post(
            "/api/v1/navidrome/playlist/generate",
            json=_generate_body(plays=[{**_PLAY, "playcount": 1}]),
        )

        assert response.status_code == 200
        mock_navidrome_service.generate_playlists.assert_called_once()

    # Proves: more plays than the plugin API's maximum are refused.
    @pytest.mark.spec("20261221-061019-navidrome-data-remains-owned-by-the-plugin-and-crosses-nomarr-only-as-re")
    def test_too_many_plays_are_rejected(self, client: TestClient) -> None:
        response = client.post(
            "/api/v1/navidrome/playlist/generate",
            json=_generate_body(plays=[_PLAY] * (PLAYLIST_TOP_PLAYS + 1)),
        )

        assert response.status_code == 422

    # Proves: the genre cap only applies to the genre playlist type.
    @pytest.mark.spec("20261221-061019-navidrome-data-remains-owned-by-the-plugin-and-crosses-nomarr-only-as-re")
    def test_max_genre_playlists_needs_genre_type(self, client: TestClient, mock_navidrome_service: MagicMock) -> None:
        response = client.post("/api/v1/navidrome/playlist/generate", json=_generate_body(max_genre_playlists=3))

        assert response.status_code == 422
        mock_navidrome_service.generate_playlists.assert_not_called()


@pytest.mark.integration
@pytest.mark.mocked
class TestEnrolEndpoint:
    """Spec: /enroll is authorised by the one-time code alone and returns the plugin's credentials."""

    @pytest.mark.spec("20261221-061019-navidrome-plugin-enrolment-uses-a-short-lived-single-use-code-and-issues")
    def test_valid_code_returns_credential_and_access_token(self, app: FastAPI, client: TestClient) -> None:
        from nomarr.facades.keys import NavidromeEnrolment
        from nomarr.interfaces.api.auth import get_key_service

        keys = MagicMock()
        keys.enrol_navidrome_client.return_value = NavidromeEnrolment("c1", "nmc1.c1.s", "cid", "csec")
        app.dependency_overrides[get_key_service] = lambda: keys

        response = client.post("/api/v1/navidrome/enroll", json={"code": "abcdefgh12", "name": "pod"})

        assert response.status_code == 200
        assert response.json() == {
            "client_id": "c1",
            "credential": "nmc1.c1.s",
            "cf_access_client_id": "cid",
            "cf_access_client_secret": "csec",
        }
        keys.enrol_navidrome_client.assert_called_once_with("abcdefgh12", "pod")

    @pytest.mark.spec("20261221-061019-navidrome-plugin-enrolment-uses-a-short-lived-single-use-code-and-issues")
    def test_spent_or_unknown_code_is_403(self, app: FastAPI, client: TestClient) -> None:
        from nomarr.interfaces.api.auth import get_key_service

        keys = MagicMock()
        keys.enrol_navidrome_client.return_value = None
        app.dependency_overrides[get_key_service] = lambda: keys

        response = client.post("/api/v1/navidrome/enroll", json={"code": "abcdefgh12"})

        assert response.status_code == 403
