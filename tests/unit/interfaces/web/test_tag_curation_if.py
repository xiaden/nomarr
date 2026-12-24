"""Tests for tag curation interface endpoints.

The tag-curation interface owns HTTP handle encode/decode. Every ``tag_id`` /
``source_tag_ids`` / ``canonical_tag_id`` / ``source_tag_id`` that a client
sends is an opaque complete-``TagRef`` handle decoded to a ``TagRef`` before
the service call, and every listed ``id`` is an opaque handle encoded from the
complete natural identity. These tests exercise that boundary through the real
HTTP layer (TestClient) with the service mocked below the boundary.
"""

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_tag_dataclass import TagRef
from nomarr.helpers.exceptions import TagNotFoundError
from nomarr.helpers.song_locator_codec import encode_song_locator
from nomarr.helpers.tag_handle_codec import decode_tag_handle, encode_tag_handle
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web import tag_curation_if
from nomarr.interfaces.api.web.dependencies import get_library_service, get_tagging_service

if TYPE_CHECKING:
    from collections.abc import Iterator


def _handle(name: str, value: object, namespace: str = "default") -> str:
    """Encode a complete natural identity into an opaque wire handle."""
    return encode_tag_handle(TagRef(name=name, value=value, namespace=namespace))


_LIBRARY_UUID = "6313b0d3-d270-47a8-9e0d-21e8255107e3"
_LIBRARY = LibraryIdentity(library_uuid=_LIBRARY_UUID, name="Test Library", root_path="D:/Music/Test")
_FILE_TOKEN = encode_song_locator(SongIdentity(library=_LIBRARY, normalized_path="songs/song.flac"))


@pytest.fixture
def mock_library_service() -> MagicMock:
    """Create a mock library service."""
    return MagicMock()


@pytest.fixture
def mock_tagging_service() -> MagicMock:
    """Create a mock tagging service."""
    service = MagicMock()
    service.count_changed_on_disk.return_value = 0
    return service


@pytest.fixture
def app(
    mock_library_service: MagicMock,
    mock_tagging_service: MagicMock,
) -> FastAPI:
    """Create a test FastAPI app with mocked dependencies."""
    test_app = FastAPI()
    test_app.include_router(tag_curation_if.router)

    async def mock_verify_session() -> None:
        return None

    test_app.dependency_overrides[verify_session] = mock_verify_session
    test_app.dependency_overrides[get_library_service] = lambda: mock_library_service
    test_app.dependency_overrides[get_tagging_service] = lambda: mock_tagging_service

    return test_app


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """Create a test client."""
    with TestClient(app) as c:
        yield c


def _unauthed_app(mock_tagging_service: MagicMock) -> FastAPI:
    """App whose verify_session always rejects the request (auth preservation)."""
    test_app = FastAPI()
    test_app.include_router(tag_curation_if.router)

    async def reject_session() -> None:
        raise HTTPException(status_code=401, detail="Not authenticated")

    test_app.dependency_overrides[verify_session] = reject_session
    test_app.dependency_overrides[get_tagging_service] = lambda: mock_tagging_service
    return test_app


@pytest.mark.unit
class TestMergeTags:
    """Tests for POST /tag-curation/merge endpoint."""

    @pytest.mark.spec("20261221-073411-curation-edits-the-service-refuses-are-answered-400-with-the-service-s-r")
    def test_merge_tags_value_error(
        self,
        client: TestClient,
        mock_tagging_service: MagicMock,
    ) -> None:
        """Should return 400 when the service raises ValueError."""
        mock_tagging_service.merge_tags.side_effect = ValueError("Invalid tag IDs")

        response = client.post(
            "/tag-curation/merge",
            json={
                "source_tag_ids": [_handle("genre", "Electronic")],
                "canonical_tag_id": _handle("genre", "EDM"),
            },
        )

        assert response.status_code == 400
        assert "Invalid tag IDs" in response.json()["detail"]


@pytest.mark.unit
class TestListTagValues:
    """Tests for GET /tag-curation/value endpoint."""

    @pytest.mark.spec("20261221-073410-a-handle-drives-lookup-rename-merge-and-split-a-malformed-handle-is-400-")
    def test_list_tag_values_emits_opaque_handles(
        self,
        client: TestClient,
        mock_tagging_service: MagicMock,
    ) -> None:
        """Listed ids are complete-TagRef handles; public field set is unchanged."""
        mock_tagging_service.list_tag_values.return_value = {
            "tags": [
                {
                    "id": "rock",
                    "name": "genre",
                    "value": "rock",
                    "raw_value": "rock",
                    "namespace": "default",
                    "song_count": 10,
                },
                {
                    "id": "Electronic",
                    "name": "genre",
                    "value": "Electronic",
                    "raw_value": "Electronic",
                    "namespace": "default",
                    "song_count": 5,
                },
            ],
            "total": 2,
        }

        response = client.get(
            "/tag-curation/value",
            params={"name": "genre", "limit": 100, "offset": 0},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 2
        assert len(data["tags"]) == 2
        # Public field set unchanged (no namespace leak).
        assert set(data["tags"][0].keys()) == {"id", "name", "value", "song_count"}
        assert data["tags"][0]["name"] == "genre"
        assert data["tags"][0]["value"] == "rock"
        # The opaque id decodes back to the complete natural identity.
        assert decode_tag_handle(data["tags"][0]["id"]) == TagRef(name="genre", value="rock", namespace="default")
        assert decode_tag_handle(data["tags"][1]["id"]) == TagRef(name="genre", value="Electronic", namespace="default")
        mock_tagging_service.list_tag_values.assert_called_once_with(name="genre", prefix=None, limit=100, offset=0)

    @pytest.mark.spec("20261221-073410-a-handle-drives-lookup-rename-merge-and-split-a-malformed-handle-is-400-")
    def test_listing_is_namespace_distinct(
        self,
        client: TestClient,
        mock_tagging_service: MagicMock,
    ) -> None:
        """Identical (name, value) in default vs nom namespaces yield distinct handles."""
        mock_tagging_service.list_tag_values.return_value = {
            "tags": [
                {
                    "id": "happy",
                    "name": "mood",
                    "value": "happy",
                    "raw_value": "happy",
                    "namespace": "default",
                    "song_count": 4,
                },
                {
                    "id": "happy",
                    "name": "mood",
                    "value": "happy",
                    "raw_value": "happy",
                    "namespace": "nom",
                    "song_count": 7,
                },
            ],
            "total": 2,
        }

        response = client.get("/tag-curation/value", params={"name": "mood"})

        assert response.status_code == 200
        data = response.json()
        assert len(data["tags"]) == 2
        default_id, nom_id = data["tags"][0]["id"], data["tags"][1]["id"]
        assert default_id != nom_id
        assert decode_tag_handle(default_id) == TagRef(name="mood", value="happy", namespace="default")
        assert decode_tag_handle(nom_id) == TagRef(name="mood", value="happy", namespace="nom")


@pytest.mark.unit
class TestGetTagSongs:
    """Tests for GET /tag-curation/{tag_id}/song endpoint."""

    @pytest.mark.spec("20261221-073410-a-handle-drives-lookup-rename-merge-and-split-a-malformed-handle-is-400-")
    def test_get_tag_songs_malformed_handle_returns_400(
        self,
        client: TestClient,
        mock_tagging_service: MagicMock,
    ) -> None:
        """A malformed (non-handle) path id is malformed input -> 400, not 404."""
        response = client.get("/tag-curation/not-a-handle/song")

        assert response.status_code == 400
        mock_tagging_service.get_tag_songs.assert_not_called()

    @pytest.mark.spec("20261221-073410-a-handle-drives-lookup-rename-merge-and-split-a-malformed-handle-is-400-")
    def test_get_tag_songs_missing_identity_returns_404(
        self,
        client: TestClient,
        mock_tagging_service: MagicMock,
    ) -> None:
        """A valid handle for a missing identity keeps the route's 404 behavior."""
        mock_tagging_service.get_tag_songs.side_effect = ValueError("Tag not found: genre=Electronic")

        response = client.get(
            f"/tag-curation/{_handle('genre', 'Electronic')}/song",
        )

        assert response.status_code == 404
        assert "Tag not found" in response.json()["detail"]


@pytest.mark.unit
class TestIdentityRoundTrips:
    """Codec round trips through the real HTTP layer (list -> lookup continuity)."""

    @pytest.mark.spec("20261221-073410-a-handle-drives-lookup-rename-merge-and-split-a-malformed-handle-is-400-")
    def test_listing_to_lookup_continuity(
        self,
        client: TestClient,
        mock_tagging_service: MagicMock,
    ) -> None:
        """A listed handle drives the subsequent song lookup with the same identity."""
        mock_tagging_service.list_tag_values.return_value = {
            "tags": [
                {
                    "id": "Electronic",
                    "name": "genre",
                    "value": "Electronic",
                    "raw_value": "Electronic",
                    "namespace": "default",
                    "song_count": 5,
                },
            ],
            "total": 1,
        }
        mock_tagging_service.get_tag_songs.return_value = {"songs": [], "total": 0}

        listed = client.get("/tag-curation/value", params={"name": "genre"})
        assert listed.status_code == 200
        handle = listed.json()["tags"][0]["id"]

        # The listed opaque handle is a complete identity; feeding it to the song
        # lookup reaches the service with that exact TagRef (never a value-only id).
        looked_up = client.get(f"/tag-curation/{handle}/song")
        assert looked_up.status_code == 200
        mock_tagging_service.get_tag_songs.assert_called_once_with(
            identity=TagRef(name="genre", value="Electronic", namespace="default"),
            limit=50,
            offset=0,
        )

    @pytest.mark.spec("20261221-073410-a-handle-drives-lookup-rename-merge-and-split-a-malformed-handle-is-400-")
    @pytest.mark.parametrize("natural_value", ["120", 120])
    def test_numeric_natural_value(
        self,
        client: TestClient,
        mock_tagging_service: MagicMock,
        natural_value: object,
    ) -> None:
        """Numeric 120 is data: the string and int natural forms stay distinct."""
        mock_tagging_service.get_tag_songs.return_value = {"songs": [], "total": 0}
        handle = _handle("bpm", natural_value)
        client.get(f"/tag-curation/{handle}/song")
        decoded = decode_tag_handle(handle)
        # Value-type-preserving: '120' string vs 120 int round-trip distinctly.
        assert isinstance(decoded.value, type(natural_value))
        assert decoded.value == natural_value
        assert decoded == TagRef(name="bpm", value=natural_value, namespace="default")
        mock_tagging_service.get_tag_songs.assert_called_once_with(
            identity=decoded,
            limit=50,
            offset=0,
        )

    @pytest.mark.spec("20261221-073410-a-handle-drives-lookup-rename-merge-and-split-a-malformed-handle-is-400-")
    def test_unicode_value_round_trip(
        self,
        client: TestClient,
        mock_tagging_service: MagicMock,
    ) -> None:
        """Unicode and reserved characters survive a full HTTP round trip."""
        value = "Électronique/ロック 😀"
        mock_tagging_service.get_tag_songs.return_value = {"songs": [], "total": 0}
        handle = _handle("genre", value)
        response = client.get(f"/tag-curation/{handle}/song")
        assert response.status_code == 200
        mock_tagging_service.get_tag_songs.assert_called_once_with(
            identity=TagRef(name="genre", value=value, namespace="default"),
            limit=50,
            offset=0,
        )

    @pytest.mark.spec("20261221-073410-a-handle-drives-lookup-rename-merge-and-split-a-malformed-handle-is-400-")
    def test_default_vs_nom_namespace_distinct(
        self,
        client: TestClient,
        mock_tagging_service: MagicMock,
    ) -> None:
        """default and nom namespaces address different natural identities."""
        mock_tagging_service.get_tag_songs.return_value = {"songs": [], "total": 0}
        default_handle = _handle("mood", "happy", namespace="default")
        nom_handle = _handle("mood", "happy", namespace="nom")
        assert default_handle != nom_handle
        assert decode_tag_handle(default_handle).namespace == "default"
        assert decode_tag_handle(nom_handle).namespace == "nom"

        client.get(f"/tag-curation/{nom_handle}/song")
        mock_tagging_service.get_tag_songs.assert_called_once_with(
            identity=TagRef(name="mood", value="happy", namespace="nom"),
            limit=50,
            offset=0,
        )

    @pytest.mark.spec("20261221-073410-a-handle-drives-lookup-rename-merge-and-split-a-malformed-handle-is-400-")
    def test_stale_handle_after_rename_returns_404(
        self,
        client: TestClient,
        mock_tagging_service: MagicMock,
    ) -> None:
        """After a rename the old identity's handle no longer resolves (404)."""
        old_handle = _handle("genre", "Electronic")

        def _renamed_not_found(identity, limit, offset):
            raise ValueError(f"Tag not found: {identity.name}={identity.value}")

        mock_tagging_service.get_tag_songs.side_effect = _renamed_not_found
        response = client.get(f"/tag-curation/{old_handle}/song")
        assert response.status_code == 404
        assert "Tag not found" in response.json()["detail"]


@pytest.mark.unit
class TestCommitPendingTags:
    """Tests for POST /tag-curation/commit endpoint."""

    @pytest.mark.spec("20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e")
    def test_commit_pending_tags_success(
        self,
        client: TestClient,
        mock_library_service: MagicMock,
        mock_tagging_service: MagicMock,
    ) -> None:
        """Should commit pending tags and return result."""
        library = Library(name="lib1", root_path="/music")
        mock_library_service.get_library_by_name.return_value = library
        mock_tagging_service.commit_pending_tags.return_value = {
            "started": True,
            "pending_files": 5,
        }

        response = client.post(
            "/tag-curation/commit",
            json={"library_id": "lib1"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["started"] is True
        assert data["pending_files"] == 5
        mock_library_service.get_library_by_name.assert_called_once_with("lib1")
        mock_tagging_service.commit_pending_tags.assert_called_once_with(library=library, requested_mode="none")

    @pytest.mark.spec("20261221-073412-files-changed-by-another-app-count-as-waiting-until-written-and-the-cura")
    def test_commit_can_write_over_files_another_app_changed(
        self,
        client: TestClient,
        mock_tagging_service: MagicMock,
    ) -> None:
        # Spec: files another app changed (Lidarr retagging) are written only on a decision; "files"
        # writes Nomarr's tags over them.
        mock_tagging_service.commit_pending_tags.return_value = {"started": True, "pending_files": 3}

        response = client.post("/tag-curation/commit", json={"overwrite": "files"})

        assert response.status_code == 200
        mock_tagging_service.commit_pending_tags.assert_called_once_with(library=None, requested_mode="files")
        assert client.post("/tag-curation/commit", json={"overwrite": "everything"}).status_code == 422


@pytest.mark.unit
class TestGetPendingCommitCount:
    """Tests for GET /tag-curation/pending-count endpoint."""

    @pytest.mark.spec("20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e")
    def test_get_pending_count_success(
        self,
        client: TestClient,
        mock_tagging_service: MagicMock,
    ) -> None:
        """Should get pending commit count."""
        mock_tagging_service.get_pending_commit_count.return_value = 10

        response = client.get("/tag-curation/pending-count")

        assert response.status_code == 200
        data = response.json()
        assert data["count"] == 10
        mock_tagging_service.get_pending_commit_count.assert_called_once()

    @pytest.mark.spec("20261221-073412-files-changed-by-another-app-count-as-waiting-until-written-and-the-cura")
    def test_pending_count_says_how_many_another_app_changed(
        self,
        client: TestClient,
        mock_tagging_service: MagicMock,
    ) -> None:
        # Spec: Curate shows how many pending files wait on a decision because another app
        # changed them, instead of leaving them silently unwritten.
        mock_tagging_service.get_pending_commit_count.return_value = 1760
        mock_tagging_service.count_changed_on_disk.return_value = 1758

        data = client.get("/tag-curation/pending-count").json()

        assert (data["count"], data["changed_on_disk"]) == (1760, 1758)


@pytest.mark.unit
class TestUpdateFileTags:
    """Tests for PATCH /tag-curation/file/{file_id}/tag endpoint.

    ``file_id`` is the opaque ``nom1`` SongLocator token (decoded via
    ``decode_song_locator_or_400``) after the pre-production hard cut.
    """

    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    def test_update_file_tags_rejects_malformed_token_and_forwards_valid(
        self,
        client: TestClient,
        mock_tagging_service: MagicMock,
    ) -> None:
        """Regression: the route validates the opaque token at the boundary like songs_if."""
        mock_tagging_service.update_song_tags.return_value = {
            "file_id": _FILE_TOKEN,
            "name": "genre",
            "tags": [],
            "added_song_tags": 0,
            "removed_song_tags": 0,
            "added_tags": 0,
            "removed_tags": 0,
            "missing_songs": 0,
        }

        # Ordinary integer / malformed → 400 at the boundary, service not called.
        response = client.patch(
            "/tag-curation/file/123/tag",
            json={"name": "genre", "values": ["rock"]},
        )

        assert response.status_code == 400
        assert response.json()["detail"] == "Invalid SongLocator token"
        mock_tagging_service.update_song_tags.assert_not_called()

        # Valid opaque token → passes the boundary gate and is forwarded verbatim.
        response = client.patch(
            f"/tag-curation/file/{_FILE_TOKEN}/tag",
            json={"name": "genre", "values": ["rock"]},
        )

        assert response.status_code == 200
        mock_tagging_service.update_song_tags.assert_called_once_with(
            song_id=_FILE_TOKEN, name="genre", values=["rock"]
        )


@pytest.mark.unit
class TestCurationResponsesCarryTheCounts:
    """Each curation edit answers with the counts the service computed, zeros included."""

    @pytest.mark.spec("20261221-173300-every-operation-that-changes-data-reports-what-it-changed")
    @pytest.mark.parametrize(
        ("method", "call", "path", "body", "counts"),
        [
            (
                "rename_tag",
                "post",
                "/tag-curation/rename",
                {"tag_id": _handle("genre", "a"), "new_value": "b"},
                {"added_tags": 0, "changed_song_tags": 0, "removed_song_tags": 0, "removed_tags": 0},
            ),
            (
                "merge_tags",
                "post",
                "/tag-curation/merge",
                {"source_tag_ids": [_handle("genre", "a")], "canonical_tag_id": _handle("genre", "b")},
                {"changed_song_tags": 4, "removed_song_tags": 1, "removed_tags": 1},
            ),
            (
                "split_tag",
                "post",
                "/tag-curation/split",
                {"source_tag_id": _handle("genre", "a"), "song_ids": [], "new_value": "b"},
                {
                    "added_tags": 1,
                    "changed_song_tags": 2,
                    "removed_song_tags": 0,
                    "removed_tags": 0,
                    "missing_songs": 0,
                    "missing_song_tags": 3,
                },
            ),
            (
                "remove_tag",
                "post",
                "/tag-curation/remove",
                {"tag_id": _handle("genre", "a")},
                {"removed_song_tags": 0, "removed_tags": 0, "missing_songs": 0, "missing_song_tags": 0},
            ),
            (
                "add_tag",
                "post",
                "/tag-curation/add",
                {"tag_id": _handle("genre", "a"), "song_ids": []},
                {"added_song_tags": 2, "added_tags": 1, "unchanged_song_tags": 1, "missing_songs": 1},
            ),
        ],
    )
    @pytest.mark.proves("reports what it did as whole-number counts, never a yes/no flag or a message alone.")
    def test_response_is_the_service_counts(
        self,
        client: TestClient,
        mock_tagging_service: MagicMock,
        method: str,
        call: str,
        path: str,
        body: dict,
        counts: dict[str, int],
    ) -> None:
        getattr(mock_tagging_service, method).return_value = counts

        response = getattr(client, call)(path, json=body)

        assert response.status_code == 200
        assert response.json() == counts

    @pytest.mark.spec("20261221-173300-every-operation-that-changes-data-reports-what-it-changed")
    @pytest.mark.proves("reports what it did as whole-number counts, never a yes/no flag or a message alone.")
    def test_file_tag_edit_answers_with_tags_and_counts(
        self, client: TestClient, mock_tagging_service: MagicMock
    ) -> None:
        mock_tagging_service.update_song_tags.return_value = {
            "file_id": _FILE_TOKEN,
            "name": "genre",
            "tags": [],
            "added_song_tags": 1,
            "removed_song_tags": 0,
            "added_tags": 1,
            "removed_tags": 0,
            "missing_songs": 0,
        }

        response = client.patch(f"/tag-curation/file/{_FILE_TOKEN}/tag", json={"name": "genre", "values": ["rock"]})

        assert response.status_code == 200
        assert response.json() == mock_tagging_service.update_song_tags.return_value


@pytest.mark.unit
class TestStaleAndTypedHandles:
    """A token for a tag that no longer exists is 404; a numeric tag's token keeps its type."""

    @pytest.mark.spec("20261221-073410-a-handle-drives-lookup-rename-merge-and-split-a-malformed-handle-is-400-")
    @pytest.mark.parametrize(
        ("path", "method", "body"),
        [
            ("/tag-curation/rename", "rename_tag", {"tag_id": _handle("genre", "Gone"), "new_value": "x"}),
            (
                "/tag-curation/merge",
                "merge_tags",
                {"source_tag_ids": [_handle("genre", "Gone")], "canonical_tag_id": _handle("genre", "EDM")},
            ),
            (
                "/tag-curation/split",
                "split_tag",
                {"source_tag_id": _handle("genre", "Gone"), "song_ids": [], "new_value": "x"},
            ),
            ("/tag-curation/remove", "remove_tag", {"tag_id": _handle("genre", "Gone")}),
        ],
    )
    @pytest.mark.proves("a well-formed token for a tag that no longer exists is 404")
    def test_a_vanished_tag_is_404_not_400(
        self, client: TestClient, mock_tagging_service: MagicMock, path: str, method: str, body: dict
    ) -> None:
        getattr(mock_tagging_service, method).side_effect = TagNotFoundError("Tag not found")

        response = client.post(path, json=body)

        assert response.status_code == 404

    @pytest.mark.spec("20261221-073410-a-handle-drives-lookup-rename-merge-and-split-a-malformed-handle-is-400-")
    @pytest.mark.proves("value type included (the text '120' and the number 120 are different tags)")
    def test_the_handle_of_a_numeric_value_addresses_the_number_not_its_text(
        self, client: TestClient, mock_tagging_service: MagicMock
    ) -> None:
        mock_tagging_service.list_tag_values.return_value = {
            "tags": [
                {
                    "id": "120",
                    "name": "bpm",
                    "value": "120",
                    "raw_value": 120,
                    "namespace": "default",
                    "song_count": 3,
                }
            ],
            "total": 1,
        }

        response = client.get("/tag-curation/value", params={"name": "bpm"})

        handle = response.json()["tags"][0]["id"]
        assert decode_tag_handle(handle) == TagRef(name="bpm", value=120, namespace="default")


@pytest.mark.unit
class TestCommitOverwriteInBodyOnly:
    @pytest.mark.spec("20261221-073412-manual-tag-writes-take-an-explicit-overwrite-decision-of-none-files-or-d")
    @pytest.mark.proves("a query-string overwrite")
    def test_an_overwrite_in_the_query_string_is_refused_before_anything_is_written(
        self, client: TestClient, mock_tagging_service: MagicMock
    ) -> None:
        response = client.post("/tag-curation/commit", params={"overwrite": "files"}, json={})

        assert response.status_code == 422
        mock_tagging_service.commit_pending_tags.assert_not_called()
