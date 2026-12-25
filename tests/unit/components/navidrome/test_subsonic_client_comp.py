"""Tests for subsonic_client_comp.py."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
import requests

from nomarr.components.navidrome.subsonic_client_comp import SubsonicClient
from nomarr.helpers.exceptions import SubsonicApiError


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
class TestSubsonicErrorHandling:
    """Verify Subsonic error response handling."""

    @pytest.mark.spec("20261221-101950-a-refused-or-failed-write-changes-nothing")
    @pytest.mark.proves("No failure is silent")
    @patch.object(requests.Session, "post")
    def test_subsonic_error_raises_exception(self, mock_post: MagicMock) -> None:
        """Non-ok Subsonic response raises SubsonicApiError."""
        mock_post.return_value = _mock_response(_error_response(code=40, message="Wrong username or password"))
        client = SubsonicClient("http://navidrome:4533", "wrong")

        with pytest.raises(SubsonicApiError) as exc_info:
            client.start_scan()

        assert exc_info.value.code == 40
        assert "Wrong username or password" in exc_info.value.message

    @pytest.mark.spec("20261221-101950-a-refused-or-failed-write-changes-nothing")
    @pytest.mark.proves("No failure is silent")
    @patch.object(requests.Session, "post")
    def test_http_error_propagates(self, mock_post: MagicMock) -> None:
        """HTTP-level errors (404, 500) are raised as requests exceptions."""
        mock_resp = MagicMock(spec=requests.Response)
        mock_resp.raise_for_status.side_effect = requests.HTTPError(
            "Server Error",
            response=mock_resp,
        )
        mock_post.return_value = mock_resp
        client = SubsonicClient("http://navidrome:4533", "secret")

        with pytest.raises(requests.HTTPError):
            client.start_scan()


@pytest.mark.spec("20261222-014946-nomarr-only-contacts-fixed-known-hosts-or-the-hosts-the-admin-configured")
@pytest.mark.proves("a redirect is followed only to a host the source allows.")
@pytest.mark.unit
def test_redirect_from_navidrome_is_refused_not_followed() -> None:
    """Spec: Subsonic calls go to the configured URL plus /rest/{endpoint}; a redirect does not move them."""
    client = SubsonicClient("http://navidrome.lan:4533", "key")
    redirect = _mock_response({}, status_code=302)
    redirect.is_redirect = True
    with patch.object(client._http, "post", return_value=redirect) as post, pytest.raises(requests.HTTPError):
        client.start_scan()
    assert post.call_count == 1
    assert post.call_args.kwargs["allow_redirects"] is False
    assert post.call_args.args[0] == "http://navidrome.lan:4533/rest/startScan.view"


@pytest.mark.spec("20261221-101950-telemetry-and-logs-stay-low-volume-and-free-of-credentials")
@pytest.mark.spec("20261225-080710-nomarr-signs-in-to-navidrome-with-an-api-key-sent-in-the-body-of-the-req")
@pytest.mark.proves("Traces and log lines never carry credentials")
@pytest.mark.proves("The key goes in the body of the request, never in the address")
@pytest.mark.unit
def test_the_api_key_is_sent_alone_and_is_not_in_the_address_or_in_the_text_of_an_error() -> None:
    """Spec: requests puts the address in its errors, and a failed rescan logs that error."""
    client = SubsonicClient("http://127.0.0.1:9", "nds_made-up")  # nothing listens on port 9
    with pytest.raises(requests.ConnectionError) as caught:
        client.start_scan()

    sent = caught.value.request
    assert sent is not None and sent.method == "POST"
    fields = dict(part.split("=") for part in str(sent.body).split("&"))
    assert fields["apiKey"] == "nds_made-up"
    assert not {"u", "p", "t", "s"} & fields.keys()  # Navidrome refuses a key next to these
    assert "nds_made-up" not in str(sent.url)
    assert "nds_made-up" not in str(caught.value)
