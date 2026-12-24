"""Tests for subsonic_client_comp.py."""

from __future__ import annotations

import hashlib
from unittest.mock import MagicMock, patch

import pytest
import requests

from nomarr.components.navidrome.subsonic_client_comp import SubsonicClient
from nomarr.helpers.exceptions import SubsonicApiError


def _ok_response(body: dict | None = None) -> dict:
    """Build a wrapped Subsonic JSON response with status=ok."""
    resp: dict = {"subsonic-response": {"status": "ok", "version": "1.16.1"}}
    if body:
        resp["subsonic-response"].update(body)
    return resp


def _error_response(code: int = 40, message: str = "Wrong credentials") -> dict:
    """Build a Subsonic error JSON response."""
    return {
        "subsonic-response": {
            "status": "failed",
            "version": "1.16.1",
            "error": {"code": code, "message": message},
        }
    }


def _mock_response(json_data: dict, status_code: int = 200) -> MagicMock:
    """Create a mock requests Response."""
    resp = MagicMock(spec=requests.Response)
    resp.status_code = status_code
    resp.json.return_value = json_data
    resp.raise_for_status.return_value = None
    resp.is_redirect = False
    return resp


@pytest.mark.unit
class TestSubsonicAuthTokenGeneration:
    """Verify Subsonic token authentication scheme."""

    @pytest.mark.spec("20261221-073412-subsonic-requests-carry-the-standard-parameters-and-a-salted-md5-token")
    @pytest.mark.proves("u, t, s, v (1.16.1), c (nomarr) and f (json)")
    def test_auth_params_contain_required_keys(self) -> None:
        """Auth params must include u, t, s, v, c, f."""
        client = SubsonicClient("http://navidrome:4533", "admin", "secret")
        params = client._make_auth_params()

        assert params["u"] == "admin"
        assert params["v"] == "1.16.1"
        assert params["c"] == "nomarr"
        assert params["f"] == "json"
        assert "t" in params
        assert "s" in params

    @pytest.mark.spec("20261221-073412-subsonic-requests-carry-the-standard-parameters-and-a-salted-md5-token")
    @pytest.mark.proves("t is md5(password + salt)")
    def test_token_is_md5_of_password_plus_salt(self) -> None:
        """Token must be md5(password + salt)."""
        client = SubsonicClient("http://navidrome:4533", "admin", "secret")
        params = client._make_auth_params()

        expected = hashlib.md5(("secret" + params["s"]).encode()).hexdigest()
        assert params["t"] == expected

    @pytest.mark.spec("20261221-073412-subsonic-requests-carry-the-standard-parameters-and-a-salted-md5-token")
    @pytest.mark.proves("with a fresh salt on every request")
    def test_salt_changes_per_request(self) -> None:
        """Each call should generate a unique salt."""
        client = SubsonicClient("http://navidrome:4533", "admin", "secret")
        params1 = client._make_auth_params()
        params2 = client._make_auth_params()

        assert params1["s"] != params2["s"]


@pytest.mark.unit
class TestSubsonicUrlConstruction:
    """Verify URL construction and parameter encoding."""

    @pytest.mark.spec("20261221-073412-subsonic-requests-carry-the-standard-parameters-and-a-salted-md5-token")
    @patch.object(requests.Session, "get")
    @pytest.mark.proves("Requests go to {base_url}/rest/<endpoint>.view")
    def test_url_includes_rest_endpoint(self, mock_get: MagicMock) -> None:
        """Request URL is {base_url}/rest/{endpoint}."""
        mock_get.return_value = _mock_response(_ok_response())
        client = SubsonicClient("http://navidrome:4533", "admin", "secret")

        client.ping()

        call_args = mock_get.call_args
        assert call_args[0][0] == "http://navidrome:4533/rest/ping.view"


@pytest.mark.unit
class TestSubsonicJsonResponseParsing:
    """Verify JSON response body parsing."""

    @pytest.mark.spec("20261221-073412-the-subsonic-client-answers-ping-with-a-boolean-and-raises-subsonicapier")
    @patch.object(requests.Session, "get")
    @pytest.mark.proves("ping() answers True only for an ok response")
    def test_ping_returns_true_on_ok(self, mock_get: MagicMock) -> None:
        """ping() returns True when status is ok."""
        mock_get.return_value = _mock_response(_ok_response())
        client = SubsonicClient("http://navidrome:4533", "admin", "secret")

        assert client.ping() is True

    @pytest.mark.spec("20261221-073412-the-subsonic-client-answers-ping-with-a-boolean-and-raises-subsonicapier")
    @patch.object(requests.Session, "get")
    @pytest.mark.proves("False for a Subsonic error")
    def test_ping_returns_false_on_error(self, mock_get: MagicMock) -> None:
        """ping() returns False when server returns a Subsonic error."""
        mock_get.return_value = _mock_response(_error_response())
        client = SubsonicClient("http://navidrome:4533", "admin", "secret")

        assert client.ping() is False

    @pytest.mark.spec("20261221-073412-the-subsonic-client-answers-ping-with-a-boolean-and-raises-subsonicapier")
    @patch.object(requests.Session, "get")
    @pytest.mark.proves("False for a Subsonic error or a transport failure")
    def test_ping_returns_false_on_http_error(self, mock_get: MagicMock) -> None:
        """ping() returns False when HTTP request fails."""
        mock_get.side_effect = requests.ConnectionError("Connection refused")
        client = SubsonicClient("http://navidrome:4533", "admin", "secret")

        assert client.ping() is False


@pytest.mark.unit
class TestSubsonicRepeatedSongIdEncoding:
    """Verify repeated songId parameter encoding for createPlaylist."""

    @pytest.mark.spec("20261221-073412-subsonic-requests-carry-the-standard-parameters-and-a-salted-md5-token")
    @patch.object(requests.Session, "get")
    @pytest.mark.proves("Repeated songId parameters carry a playlist's songs")
    def test_song_ids_encoded_as_repeated_params(self, mock_get: MagicMock) -> None:
        """CreatePlaylist sends songId=X&songId=Y&songId=Z."""
        mock_get.return_value = _mock_response(_ok_response())
        client = SubsonicClient("http://navidrome:4533", "admin", "secret")

        client.create_or_replace_playlist("Test", ["s-1", "s-2", "s-3"])

        call_args = mock_get.call_args
        params = call_args[1]["params"] if "params" in call_args[1] else call_args[0][1]
        song_ids = [v for k, v in params if k == "songId"]

        assert song_ids == ["s-1", "s-2", "s-3"]

    @pytest.mark.spec("20261221-073412-subsonic-requests-carry-the-standard-parameters-and-a-salted-md5-token")
    @patch.object(requests.Session, "get")
    @pytest.mark.proves("playlistId replaces an existing playlist")
    def test_playlist_id_included_for_replace(self, mock_get: MagicMock) -> None:
        """When playlist_id is set, it is included in params."""
        mock_get.return_value = _mock_response(_ok_response())
        client = SubsonicClient("http://navidrome:4533", "admin", "secret")

        client.create_or_replace_playlist("Test", ["s-1"], playlist_id="pl-42")

        call_args = mock_get.call_args
        params = call_args[1]["params"] if "params" in call_args[1] else call_args[0][1]
        param_dict = dict(params)

        assert param_dict["playlistId"] == "pl-42"
        assert param_dict["name"] == "Test"


@pytest.mark.unit
class TestSubsonicErrorHandling:
    """Verify Subsonic error response handling."""

    @pytest.mark.spec("20261221-073412-the-subsonic-client-answers-ping-with-a-boolean-and-raises-subsonicapier")
    @patch.object(requests.Session, "get")
    @pytest.mark.proves("raise SubsonicApiError with the server's code and message")
    def test_subsonic_error_raises_exception(self, mock_get: MagicMock) -> None:
        """Non-ok Subsonic response raises SubsonicApiError."""
        mock_get.return_value = _mock_response(_error_response(code=40, message="Wrong username or password"))
        client = SubsonicClient("http://navidrome:4533", "admin", "wrong")

        with pytest.raises(SubsonicApiError) as exc_info:
            client.get_album_list2("alphabeticalByName", 500, 0)

        assert exc_info.value.code == 40
        assert "Wrong username or password" in exc_info.value.message

    @pytest.mark.spec("20261221-073412-the-subsonic-client-answers-ping-with-a-boolean-and-raises-subsonicapier")
    @patch.object(requests.Session, "get")
    @pytest.mark.proves("let HTTP errors propagate")
    def test_http_error_propagates(self, mock_get: MagicMock) -> None:
        """HTTP-level errors (404, 500) are raised as requests exceptions."""
        mock_resp = MagicMock(spec=requests.Response)
        mock_resp.raise_for_status.side_effect = requests.HTTPError(
            "Server Error",
            response=mock_resp,
        )
        mock_get.return_value = mock_resp
        client = SubsonicClient("http://navidrome:4533", "admin", "secret")

        with pytest.raises(requests.HTTPError):
            client.get_album("al-1")


@pytest.mark.spec("20261222-014946-nomarr-only-contacts-fixed-known-hosts-or-the-hosts-the-admin-configured")
@pytest.mark.unit
@pytest.mark.proves("a redirect is followed only to a host the source allows.")
def test_redirect_from_navidrome_is_refused_not_followed() -> None:
    """Spec: Subsonic calls go to the configured URL plus /rest/{endpoint}; a redirect does not move them."""
    client = SubsonicClient("http://navidrome.lan:4533", "u", "p")
    redirect = _mock_response({}, status_code=302)
    redirect.is_redirect = True
    with patch.object(client._http, "get", return_value=redirect) as get, pytest.raises(requests.HTTPError):
        client.get_playlists()
    assert get.call_count == 1
    assert get.call_args.kwargs["allow_redirects"] is False
    assert get.call_args.args[0] == "http://navidrome.lan:4533/rest/getPlaylists.view"
