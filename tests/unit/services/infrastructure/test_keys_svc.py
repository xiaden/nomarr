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
@pytest.mark.proves("logout, expiry, a password reset and a restart cannot revive an old session")
@pytest.mark.unit
@pytest.mark.mocked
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
@pytest.mark.proves(
    "and the integration API key, web session tokens, Navidrome plugin credentials and enrolment codes as SHA-384 digests, in the database and in memory, never the secret itself."
)
@pytest.mark.unit
@pytest.mark.mocked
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
@pytest.mark.proves(
    "and the integration API key, web session tokens, Navidrome plugin credentials and enrolment codes as SHA-384 digests, in the database and in memory, never the secret itself."
)
@pytest.mark.unit
@pytest.mark.mocked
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
@pytest.mark.proves("A hash or MAC that protects a secret is SHA-384 or longer.")
@pytest.mark.unit
def test_secret_digests_and_play_link_signatures_are_sha_384() -> None:
    """CNSA 2.0: a hash or MAC that protects a secret is SHA-384 or longer."""
    import hashlib
    import hmac

    from nomarr.interfaces.api import auth

    assert keys_svc._digest("token") == hashlib.sha384(b"token").hexdigest()
    expires, signature = auth.sign_play_link("song-1", now=1_000.0)
    assert signature == hmac.new(auth._play_link_key, f"song-1:{expires}".encode(), hashlib.sha384).hexdigest()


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


class _AppDb:
    """The parts of ``db.app`` the admin password and sessions live in."""

    def __init__(self) -> None:
        self.password_hash: str | None = None
        self.generated = False
        self.sessions: list[AuthSession] = []

    def get_admin_password_hash(self) -> str | None:
        return self.password_hash

    def set_admin_password_hash(self, value: str) -> None:
        self.password_hash = value

    def is_admin_password_generated(self) -> bool:
        return self.generated

    def set_admin_password_generated(self, generated: bool) -> None:
        self.generated = generated

    def save_session(self, session: AuthSession) -> None:
        self.sessions.append(session)

    def find_active_sessions(self, now: float) -> list[AuthSession]:
        return [s for s in self.sessions if s.expires_at > now]

    def delete_sessions(self, sessions: list[AuthSession]) -> None:
        self.sessions = [s for s in self.sessions if s not in sessions]

    def delete_session(self, token: str) -> None:
        self.sessions = [s for s in self.sessions if s.token != token]


@pytest.fixture
def service() -> KeyFacade:
    db = MagicMock()
    db.app = _AppDb()
    return KeyFacade(db)


@pytest.mark.spec("20261225-080822-the-password-nomarr-generates-only-serves-to-choose-another-one")
@pytest.mark.proves("It signs no one in: with it a person can only choose their own password.")
@pytest.mark.unit
def test_the_generated_password_is_replaced_by_the_first_person_who_uses_it(service: KeyFacade) -> None:
    generated = service.get_or_create_admin_password()
    assert service.must_choose_password()

    # Spec: it cannot be "chosen" again, so it never becomes the lasting password.
    with pytest.raises(ValueError, match="same as the current one"):
        service.change_admin_password(generated, generated)
    assert service.must_choose_password()

    session = service.change_admin_password(generated, "blue tram sings")
    assert session is not None and service.validate_session(session)
    assert not service.must_choose_password()
    assert service.change_admin_password(generated, "another tram sings") is None


@pytest.mark.spec("20261225-080632-a-person-can-change-the-password-and-sign-out-in-the-web-interface")
@pytest.mark.proves("Changing the password takes the current one and ends every session from before.")
@pytest.mark.unit
def test_changing_the_password_needs_the_current_one_and_ends_earlier_sessions(service: KeyFacade) -> None:
    service.get_or_create_admin_password("blue tram sings")
    assert not service.must_choose_password()  # a password from the config file is the person's own
    earlier = service.create_session()

    assert service.change_admin_password("not the password", "red boat hums") is None
    assert service.validate_session(earlier)

    now = service.change_admin_password("blue tram sings", "red boat hums")
    assert now is not None and service.validate_session(now)
    assert not service.validate_session(earlier)


@pytest.mark.spec("20261225-080632-a-password-a-person-chooses-has-at-least-8-characters-and-is-not-one-of-")
@pytest.mark.proves(
    "The check is on the server, so it holds for the web interface, the command line and the config file alike"
)
@pytest.mark.unit
@pytest.mark.parametrize(
    ("password", "why"),
    [("short77", "at least 8 characters"), ("password123", "most used"), ("PassWord123", "most used")],
)
def test_a_short_or_common_password_is_refused_wherever_it_is_set(service: KeyFacade, password: str, why: str) -> None:
    with pytest.raises(ValueError, match=why):
        service.get_or_create_admin_password(password)  # the config file
    generated = service.get_or_create_admin_password()
    with pytest.raises(ValueError, match=why):
        service.change_admin_password(generated, password)  # the web interface
    with pytest.raises(ValueError, match=why):
        service.reset_admin_password(password)  # the command line
    assert service.must_choose_password()  # nothing was changed


@pytest.mark.spec("20261225-080632-a-password-a-person-chooses-has-at-least-8-characters-and-is-not-one-of-")
@pytest.mark.proves("There are no rules about capitals, digits or symbols")
@pytest.mark.unit
def test_a_password_of_plain_words_is_accepted(service: KeyFacade) -> None:
    assert service.password_problem("blue tram sings") is None


@pytest.mark.spec("20261221-061019-web-ui-sessions-are-persisted-with-an-expiry-and-revoked-by-logout-or-pa")
@pytest.mark.proves("logout, expiry, a password reset and a restart cannot revive an old session")
@pytest.mark.unit
def test_a_session_that_ended_stays_ended_after_a_restart(service: KeyFacade, monkeypatch: pytest.MonkeyPatch) -> None:
    kept, left, expired = service.create_session(), service.create_session(), service.create_session()
    service.invalidate_session(left)
    app: _AppDb = service._db.app  # type: ignore[assignment]
    app.sessions = [
        AuthSession(token=s.token, expires_at=1.0, data=s.data) if s.token == keys_svc._digest(expired) else s
        for s in app.sessions
    ]

    keys_svc._session_cache.clear()  # what a restart does
    service.load_sessions_from_db()

    assert service.validate_session(kept)
    assert not service.validate_session(left)
    assert not service.validate_session(expired)
