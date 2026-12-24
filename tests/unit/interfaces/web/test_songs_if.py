from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dto.library_dto import (
    FileTag,
    LibrarySongWithTags,
    SearchFilesQuery,
    SearchFilesResult,
)
from nomarr.helpers.song_locator_codec import encode_song_locator
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web.dependencies import get_library_service, get_tagging_service
from nomarr.interfaces.api.web.songs_if import router as songs_router

if TYPE_CHECKING:
    from collections.abc import Iterator

_LIBRARY_UUID = "6313b0d3-d270-47a8-9e0d-21e8255107e3"
_LIBRARY = LibraryIdentity(library_uuid=_LIBRARY_UUID, name="Test Library", root_path="D:/Music/Test")
_SONG = SongIdentity(library=_LIBRARY, normalized_path="songs/song.flac")
_SONG_TOKEN = encode_song_locator(_SONG)
_REPLY_SONG = SongIdentity(library=_LIBRARY, normalized_path="songs/reply.flac")
_REPLY_TOKEN = encode_song_locator(_REPLY_SONG)


def make_library_file(file_id: str = _REPLY_TOKEN) -> LibrarySongWithTags:
    """Build a minimal library file DTO for interface tests (opaque locator + UUID)."""
    return LibrarySongWithTags(
        file_id=file_id,
        path="/music/song.flac",
        library_uuid=_LIBRARY_UUID,
        file_size=1234,
        modified_time=1710000000,
        duration_seconds=215.5,
        artist="Test Artist",
        album="Test Album",
        title="Test Song",
        calibration_version=None,
        scanned_at=1710000001,
        last_tagged_at=1710000002,
        tagged=True,
        tagged_version="v1",
        skip_auto_tag=False,
        created_at="2026-04-06T00:00:00+00:00",
        updated_at="2026-04-06T00:00:00+00:00",
        tags=[
            FileTag(
                key="genre",
                value="rock",
                tag_type="string",
                is_nomarr=False,
            )
        ],
    )


def make_search_result() -> SearchFilesResult:
    """Build a minimal paginated search result DTO."""
    return SearchFilesResult(
        songs=[make_library_file()],
        total=1,
        limit=25,
        offset=5,
    )


@pytest.fixture
def mock_library_service() -> MagicMock:
    """Provide a mocked library service dependency that resolves opaque tokens."""
    service = MagicMock()
    service.build_song_locator.side_effect = lambda library_uuid, normalized_path: SongIdentity(
        library=LibraryIdentity(library_uuid=library_uuid),
        normalized_path=normalized_path,
    )
    return service


@pytest.fixture
def mock_tagging_service() -> MagicMock:
    """Provide a mocked tagging service dependency."""
    return MagicMock()


@pytest.fixture
def app(
    mock_library_service: MagicMock,
    mock_tagging_service: MagicMock,
) -> Iterator[FastAPI]:
    """Build a minimal FastAPI app for library file endpoints."""
    test_app = FastAPI()
    test_app.include_router(songs_router, prefix="/api/web")

    async def allow_session() -> None:
        return None

    test_app.dependency_overrides[verify_session] = allow_session
    test_app.dependency_overrides[get_library_service] = lambda: mock_library_service
    test_app.dependency_overrides[get_tagging_service] = lambda: mock_tagging_service

    yield test_app

    test_app.dependency_overrides.clear()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """Create a TestClient for the minimal app."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.mark.unit
@pytest.mark.mocked
class TestLibraryFilesEndpoints:
    """Tests for library file and tag routes."""

    @pytest.mark.spec("20261221-061019-library-file-search-exposes-bounded-paginated-metadata-and-tag-filters")
    @pytest.mark.proves("optional artist, album, tag-key, tag-value and tagged-status filters")
    def test_search_songs_returns_response_and_builds_query(
        self,
        client: TestClient,
        mock_library_service: MagicMock,
    ) -> None:
        """GET file search should build SearchFilesQuery and serialize opaque locators."""
        mock_library_service.search_files.return_value = make_search_result()

        response = client.get(
            "/api/web/library/file/search",
            params={
                "q": "beatles",
                "artist": "The Beatles",
                "album": "Abbey Road",
                "tag_key": "genre",
                "tag_value": "rock",
                "tagged_only": True,
                "limit": 25,
                "offset": 5,
            },
        )

        assert response.status_code == 200
        assert response.json() == {
            "files": [
                {
                    "file_id": _REPLY_TOKEN,
                    "path": "/music/song.flac",
                    "library_uuid": _LIBRARY_UUID,
                    "file_size": 1234,
                    "modified_time": 1710000000,
                    "duration_seconds": 215.5,
                    "artist": "Test Artist",
                    "album": "Test Album",
                    "title": "Test Song",
                    "calibration_version": None,
                    "scanned_at": 1710000001,
                    "last_tagged_at": 1710000002,
                    "tagged": True,
                    "tagged_version": "v1",
                    "skip_auto_tag": False,
                    "created_at": "2026-04-06T00:00:00+00:00",
                    "updated_at": "2026-04-06T00:00:00+00:00",
                    "tags": [
                        {
                            "key": "genre",
                            "value": "rock",
                            "tag_type": "string",
                            "is_nomarr": False,
                        }
                    ],
                }
            ],
            "total": 1,
            "limit": 25,
            "offset": 5,
        }
        query = mock_library_service.search_files.call_args.args[0]
        assert isinstance(query, SearchFilesQuery)
        assert query == SearchFilesQuery(
            query_text="beatles",
            artist="The Beatles",
            album="Abbey Road",
            tag_key="genre",
            tag_value="rock",
            tagged_only=True,
            limit=25,
            offset=5,
        )

    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    @pytest.mark.proves("Outside persistence a song is addressed only by an opaque token")
    def test_get_files_by_ids_decodes_tokens_to_semantic_locators(
        self,
        client: TestClient,
        mock_library_service: MagicMock,
    ) -> None:
        """POST by-ids should resolve every opaque token to a semantic locator before the service call."""
        first = SongIdentity(library=_LIBRARY, normalized_path="songs/one.flac")
        second = SongIdentity(library=_LIBRARY, normalized_path="songs/two.flac")
        mock_library_service.get_files_by_ids.return_value = SearchFilesResult(
            songs=[make_library_file(file_id=_REPLY_TOKEN)],
            total=1,
            limit=1,
            offset=0,
        )

        response = client.post(
            "/api/web/library/file/by-ids",
            json={"file_ids": [encode_song_locator(first), encode_song_locator(second)]},
        )

        assert response.status_code == 200
        assert response.json()["files"][0]["file_id"] == _REPLY_TOKEN
        mock_library_service.get_files_by_ids.assert_called_once_with([first, second])

    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    @pytest.mark.proves("A malformed token is the caller's error (400) and changes nothing")
    def test_get_files_by_ids_rejects_malformed_token(
        self,
        client: TestClient,
        mock_library_service: MagicMock,
    ) -> None:
        """A malformed opaque token should surface as 400, not 500."""
        response = client.post(
            "/api/web/library/file/by-ids",
            json={"file_ids": ["not-a-locator"]},
        )

        assert response.status_code == 400
        mock_library_service.get_files_by_ids.assert_not_called()

    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    @pytest.mark.proves("a well-formed token for a song that does not exist is 404")
    def test_get_files_by_ids_propagates_404_when_locator_unknown(
        self,
        client: TestClient,
        mock_library_service: MagicMock,
    ) -> None:
        """A syntactically valid token whose song is unknown should propagate 404 and skip the service."""
        mock_library_service.build_song_locator.side_effect = ValueError("unknown song")

        response = client.post(
            "/api/web/library/file/by-ids",
            json={"file_ids": [_SONG_TOKEN]},
        )

        assert response.status_code == 404
        assert response.json() == {"detail": "Song not found"}
        mock_library_service.get_files_by_ids.assert_not_called()

    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    @pytest.mark.proves("a well-formed token for a song that does not exist is 404")
    def test_get_file_tags_returns_404_when_missing(
        self,
        client: TestClient,
        mock_library_service: MagicMock,
    ) -> None:
        """Missing files should surface as HTTP 404."""
        mock_library_service.get_song_tags.side_effect = ValueError("missing")

        response = client.get(f"/api/web/library/file/{_SONG_TOKEN}/tag")

        assert response.status_code == 404
        assert response.json() == {"detail": "File not found"}
