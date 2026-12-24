"""Unit tests for key and session management."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest

from nomarr.facades import keys as keys_svc
from nomarr.facades.keys import KeyFacade
from nomarr.helpers.dataclasses.session_dataclass import AuthSession

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture(autouse=True)
def clear_session_cache() -> Iterator[None]:
    """Isolate tests from the module-level session cache."""
    keys_svc._session_cache.clear()
    yield
    keys_svc._session_cache.clear()


@pytest.mark.spec("20261221-061019-web-ui-sessions-are-persisted-with-an-expiry-and-revoked-by-logout-or-pa")
@pytest.mark.unit
@pytest.mark.mocked
@pytest.mark.proves("so logout, expiry, a password reset, and a restart cannot revive an old session")
def test_reset_admin_password_revokes_sessions_from_cache_and_database(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Resetting the password invalidates sessions before and after restart."""
    app_db = MagicMock()
    persisted_sessions = [
        AuthSession(token=keys_svc._digest("existing-token"), expires_at=4_000_000_000.0, data={"user": "admin"}),
    ]
    app_db.find_active_sessions.side_effect = lambda _: list(persisted_sessions)
    deleted_sessions: list[AuthSession] = []

    def delete_sessions(sessions: list[AuthSession]) -> None:
        deleted_sessions.extend(sessions)
        persisted_sessions.clear()

    app_db.delete_sessions.side_effect = delete_sessions
    db = MagicMock()
    db.app = app_db
    service = KeyFacade(db)
    keys_svc._session_cache[keys_svc._digest("existing-token")] = 4_000_000_000.0
    # Cache-only token never returned by find_active_sessions — reset must clear the
    # whole cache, not just DB-matched entries.
    keys_svc._session_cache[keys_svc._digest("orphan-cache-token")] = 4_000_000_000.0

    assert service.validate_session("existing-token") is True

    with (
        patch.object(KeyFacade, "hash_password", return_value="new-hash"),
        caplog.at_level(logging.WARNING, logger="nomarr.facades.keys"),
    ):
        service.reset_admin_password("new-password")

    assert service.validate_session("existing-token") is False
    assert keys_svc._session_cache == {}
    # Simulate the live API process retaining its cache while the CLI reset deletes DB rows.
    keys_svc._session_cache[keys_svc._digest("existing-token")] = 4_000_000_000.0
    assert service.validate_session("existing-token") is False
    assert keys_svc._digest("existing-token") not in keys_svc._session_cache
    # A selective-clear implementation removing only DB-matched tokens would leave this
    # orphan in the cache — reset must evict every entry.
    assert service.validate_session("orphan-cache-token") is False
    assert [session.token for session in deleted_sessions] == [keys_svc._digest("existing-token")]
    app_db.set_admin_password_hash.assert_called_once_with("new-hash")

    assert "revoked 1 active session(s)" in caplog.text
    assert "new-password" not in caplog.text

    restarted_service = KeyFacade(db)
    assert restarted_service.load_sessions_from_db() == 0
    assert restarted_service.validate_session("existing-token") is False
    assert app_db.find_active_sessions.call_count == 4


@pytest.mark.spec("20261222-231257-sign-in-secrets-are-stored-only-as-verifiers")
@pytest.mark.unit
@pytest.mark.mocked
@pytest.mark.proves(
    "and the integration API key, web session tokens, Navidrome plugin credentials and enrolment codes as SHA-384 digests, in the database and in memory, never the secret itself."
)
def test_a_session_token_is_stored_only_as_its_digest() -> None:
    """The token signs in; what the database holds does not."""
    saved: list[AuthSession] = []
    app_db = MagicMock()
    app_db.save_session.side_effect = saved.append
    app_db.find_active_sessions.side_effect = lambda _now: list(saved)
    db = MagicMock()
    db.app = app_db
    service = KeyFacade(db)

    token = service.create_session()

    assert [s.token for s in saved] == [keys_svc._digest(token)]
    assert token not in keys_svc._session_cache
    assert service.validate_session(token) is True
    assert service.validate_session(saved[0].token) is False


@pytest.mark.spec("20261222-231257-sign-in-secrets-are-stored-only-as-verifiers")
@pytest.mark.unit
@pytest.mark.mocked
@pytest.mark.proves(
    "and the integration API key, web session tokens, Navidrome plugin credentials and enrolment codes as SHA-384 digests, in the database and in memory, never the secret itself."
)
def test_the_api_key_is_stored_only_as_its_digest() -> None:
    """The made key verifies; the stored digest does not, and nothing stored is the key."""
    stored: dict[str, str] = {}
    app_db = MagicMock()
    app_db.set_api_key_digest.side_effect = lambda digest: stored.update(digest=digest)
    app_db.get_api_key_digest.side_effect = lambda: stored.get("digest")
    db = MagicMock()
    db.app = app_db
    service = KeyFacade(db)

    assert service.has_api_key() is False
    assert service.verify_api_key("anything") is False

    key = service.regenerate_api_key()

    assert stored["digest"] != key
    assert service.verify_api_key(key) is True
    assert service.verify_api_key(stored["digest"]) is False


@pytest.mark.spec("20261222-235345-cryptography-in-nomarr-follows-nsa-s-cnsa-2-0-suite")
@pytest.mark.unit
@pytest.mark.proves("A hash or MAC that protects a secret is SHA-384 or longer.")
def test_secret_digests_and_play_link_signatures_are_sha_384() -> None:
    """CNSA 2.0: a hash or MAC that protects a secret is SHA-384 or longer."""
    import hashlib
    import hmac

    from nomarr.interfaces.api import auth

    assert keys_svc._digest("token") == hashlib.sha384(b"token").hexdigest()
    expires, signature = auth.sign_play_link("song-1", now=1_000.0)
    assert signature == hmac.new(auth._PLAY_LINK_KEY, f"song-1:{expires}".encode(), hashlib.sha384).hexdigest()


@pytest.mark.spec("20261223-194624-a-password-is-at-most-72-bytes-and-a-longer-one-is-refused-with-a-messag")
@pytest.mark.proves("A password is at most 72 bytes, and a longer one is refused with a message that says so")
def test_a_password_bcrypt_cannot_hold_is_refused_with_a_clear_error() -> None:
    """72 bytes is the most bcrypt accepts: that signs in, one more byte is refused up front."""
    longest = "a" * 72
    assert KeyFacade.verify_password(longest, KeyFacade.hash_password(longest))
    with pytest.raises(ValueError, match="at most 72 bytes"):
        KeyFacade.hash_password("a" * 73)
    with pytest.raises(ValueError, match="at most 72 bytes"):
        KeyFacade.hash_password("é" * 37)  # 74 bytes, 37 characters
