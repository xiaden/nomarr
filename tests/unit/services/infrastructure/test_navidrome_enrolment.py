"""Navidrome plugin enrolment (KeyFacade).

Spec (nomarr-navidrome-plugin README, "Enrolment"): Navidrome shows plugin settings to
every admin, so the plugin's settings hold only a one-time code. Nomarr trades
the code, once and within 15 minutes, for a credential of that client alone,
stores only hashes, and can revoke the client.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

import pytest

from nomarr.facades.keys import KeyFacade
from nomarr.helpers.constants.navidrome_limits import ENROLMENT_CODE_TTL_SECONDS
from nomarr.helpers.time_helper import now_s

if TYPE_CHECKING:
    from pathlib import Path


class _FakeApp:
    """In-memory stand-in for db.app's enrolment methods."""

    def __init__(self) -> None:
        self.codes: dict[str, int] = {}
        self.clients: dict[str, dict[str, Any]] = {}

    def put_navidrome_enrolment_code(self, code_hash: str, expires_at: int) -> None:
        self.codes[code_hash] = expires_at

    def take_navidrome_enrolment_code(self, code_hash: str) -> int | None:
        return self.codes.pop(code_hash, None)

    def put_navidrome_client(self, client_id: str, record: dict[str, Any]) -> None:
        self.clients[client_id] = record

    def get_navidrome_client(self, client_id: str) -> dict[str, Any] | None:
        return self.clients.get(client_id)

    def list_navidrome_clients(self) -> dict[str, dict[str, Any]]:
        return dict(self.clients)

    def delete_navidrome_client(self, client_id: str) -> bool:
        return self.clients.pop(client_id, None) is not None


def _facade(cf_file: Path | None = None) -> tuple[KeyFacade, _FakeApp]:
    app = _FakeApp()
    db = MagicMock()
    db.app = app
    return KeyFacade(db, cf_access_file=cf_file), app


@pytest.mark.spec("20261221-061019-navidrome-plugin-enrolment-uses-a-short-lived-single-use-code-and-issues")
@pytest.mark.proves("The code is stored hashed")
@pytest.mark.unit
@pytest.mark.mocked
def test_code_buys_one_working_credential_and_only_hashes_are_stored() -> None:
    keys, app = _facade()
    code, expires_at = keys.create_navidrome_enrolment_code()
    assert expires_at - now_s().value == pytest.approx(ENROLMENT_CODE_TTL_SECONDS, abs=5)
    assert len(app.codes) == 1 and code not in app.codes  # looked at before the code is spent and gone

    enrolment = keys.enrol_navidrome_client(code, "pod")
    assert enrolment is not None
    assert keys.verify_navidrome_client(enrolment.credential)
    assert keys.enrol_navidrome_client(code, "pod") is None  # single use

    stored = json.dumps([app.codes, app.clients])
    assert code not in stored
    assert enrolment.credential.split(".")[2] not in stored


@pytest.mark.spec("20261221-061019-navidrome-plugin-enrolment-uses-a-short-lived-single-use-code-and-issues")
@pytest.mark.proves("ends after its first use or its lifetime")
@pytest.mark.unit
@pytest.mark.mocked
def test_expired_code_is_refused() -> None:
    keys, _ = _facade()
    code, expires_at = keys.create_navidrome_enrolment_code()
    with patch("nomarr.facades.keys.now_s") as fake_now:
        fake_now.return_value.value = expires_at + 1
        assert keys.enrol_navidrome_client(code, "pod") is None


@pytest.mark.spec("20261221-061019-navidrome-plugin-enrolment-uses-a-short-lived-single-use-code-and-issues")
@pytest.mark.proves("signing out one plugin leaves the others and the API key alone")
@pytest.mark.unit
@pytest.mark.mocked
def test_wrong_and_revoked_credentials_are_refused() -> None:
    keys, _ = _facade()
    code, _ = keys.create_navidrome_enrolment_code()
    enrolment = keys.enrol_navidrome_client(code, "pod")
    assert enrolment is not None
    prefix, client_id, _secret = enrolment.credential.split(".")
    assert not keys.verify_navidrome_client(f"{prefix}.{client_id}.wrong")
    assert not keys.verify_navidrome_client("not-a-credential")
    assert [c.client_id for c in keys.list_navidrome_clients()] == [client_id]
    assert keys.revoke_navidrome_client(client_id)
    assert not keys.verify_navidrome_client(enrolment.credential)


@pytest.mark.spec("20261224-131930-enrolment-hands-the-plugin-the-cloudflare-access-service-token-when-one-")
@pytest.mark.proves("carries the client id and secret of the service token, and nothing when none is configured")
@pytest.mark.unit
@pytest.mark.mocked
def test_enrolment_hands_over_the_cloudflare_access_token_when_configured(tmp_path: Path) -> None:
    cf = tmp_path / "cf.json"
    cf.write_text(json.dumps({"result": {"client_id": "cid.access", "client_secret": "csec"}}))
    keys, _ = _facade(cf)
    code, _ = keys.create_navidrome_enrolment_code()
    enrolment = keys.enrol_navidrome_client(code, "pod")
    assert enrolment is not None
    assert (enrolment.cf_access_client_id, enrolment.cf_access_client_secret) == ("cid.access", "csec")

    lan, _ = _facade(None)
    code, _ = lan.create_navidrome_enrolment_code()
    lan_enrolment = lan.enrol_navidrome_client(code, "lan")
    assert lan_enrolment is not None
    assert lan_enrolment.cf_access_client_id is None
