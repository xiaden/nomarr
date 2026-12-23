"""The Lidarr client sends the key only as a header, shows no secret in its errors, and refuses unusable addresses.

The API key is a secret like Nomarr's others.
"""

from __future__ import annotations

import pytest
from fake_lidarr import API_KEY, FakeLidarr, fake_lidarr  # noqa: F401  (fixture)

from nomarr.components.lidarr.lidarr_client_comp import LidarrClient, LidarrError, normalize_url


@pytest.mark.spec("20261223-055551-lidarr-settings-four-keys-a-sealed-and-redacted-api-key-an-address-check")
@pytest.mark.unit
def test_calls_carry_the_key_in_a_header_and_never_in_the_url(fake_lidarr: FakeLidarr) -> None:  # noqa: F811
    client = LidarrClient(fake_lidarr.url + "/", API_KEY)

    assert client.system_status()["version"] == "3.1.2.4913"
    assert [c[3] for c in fake_lidarr.calls] == [API_KEY]
    assert API_KEY not in fake_lidarr.calls[0][1]


@pytest.mark.spec("20261223-055551-lidarr-settings-four-keys-a-sealed-and-redacted-api-key-an-address-check")
@pytest.mark.unit
def test_a_refused_key_is_reported_without_echoing_it(fake_lidarr: FakeLidarr) -> None:  # noqa: F811
    client = LidarrClient(fake_lidarr.url, "wrong-key-value")

    with pytest.raises(LidarrError, match="refused the API key") as caught:
        client.root_folders()
    assert "wrong-key-value" not in str(caught.value)


@pytest.mark.spec("20261223-055551-lidarr-settings-four-keys-a-sealed-and-redacted-api-key-an-address-check")
@pytest.mark.unit
@pytest.mark.parametrize("status", [404, 500, 503])
def test_an_error_status_is_a_lidarr_error_naming_the_call(fake_lidarr: FakeLidarr, status: int) -> None:  # noqa: F811
    fake_lidarr.status_override = status

    with pytest.raises(LidarrError, match=str(status)):
        LidarrClient(fake_lidarr.url, API_KEY).artists()


@pytest.mark.spec("20261223-055551-lidarr-settings-four-keys-a-sealed-and-redacted-api-key-an-address-check")
@pytest.mark.unit
def test_an_unreachable_lidarr_is_a_lidarr_error_that_carries_no_secret() -> None:
    client = LidarrClient("http://127.0.0.1:9", "unreachable-secret-key")

    with pytest.raises(LidarrError, match="could not be reached") as caught:
        client.system_status()
    assert "unreachable-secret-key" not in str(caught.value)


@pytest.mark.spec("20261223-055551-lidarr-settings-four-keys-a-sealed-and-redacted-api-key-an-address-check")
@pytest.mark.unit
@pytest.mark.parametrize(
    "url", ["", "lidarr:8686", "ftp://lidarr", "http://", "http://user:pw@lidarr:8686", "javascript:alert(1)"]
)
def test_an_address_that_is_not_a_plain_http_url_is_refused(url: str) -> None:
    with pytest.raises(LidarrError):
        normalize_url(url)


@pytest.mark.spec("20261223-055551-lidarr-settings-four-keys-a-sealed-and-redacted-api-key-an-address-check")
@pytest.mark.unit
def test_a_good_address_is_kept_without_its_trailing_slash_and_a_key_is_required() -> None:
    assert normalize_url(" https://lidarr.example:8686/ ") == "https://lidarr.example:8686"
    with pytest.raises(LidarrError, match="No Lidarr API key"):
        LidarrClient("http://lidarr:8686", "")


@pytest.mark.spec("20261223-055551-lidarr-settings-four-keys-a-sealed-and-redacted-api-key-an-address-check")
@pytest.mark.unit
def test_a_redirect_is_an_error_and_the_key_never_follows_it(fake_lidarr: FakeLidarr) -> None:  # noqa: F811
    elsewhere = FakeLidarr()
    elsewhere.start()
    try:
        fake_lidarr.redirect_to = f"{elsewhere.url}/api/v1/rootfolder"
        with pytest.raises(LidarrError, match="redirect"):
            LidarrClient(fake_lidarr.url, API_KEY).root_folders()
        assert elsewhere.calls == []
    finally:
        elsewhere.stop()
