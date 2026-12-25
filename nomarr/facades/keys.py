"""Key Management Service.

Centralized service for managing authentication credentials:
- Public API keys (for external integrations)
- Admin passwords (for web UI authentication)
- Session tokens (for web UI session management)

Architecture Notes:
- This service uses dependency injection: Database must be provided at construction time.
- Interfaces must NOT construct this service directly with `KeyFacade(db)`.
- The application server creates one service during app wiring; the CLI bootstrap creates
  a separate service for standalone commands.
- Session cache is process-local, while persisted sessions are authoritative for revocation.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
from dataclasses import dataclass
from typing import TYPE_CHECKING

import bcrypt

from nomarr.components.platform.password_rules_comp import password_problem
from nomarr.helpers.constants.navidrome_limits import ENROLMENT_CODE_TTL_SECONDS
from nomarr.helpers.constants.password_limits import MAX_PASSWORD_BYTES
from nomarr.helpers.dataclasses.session_dataclass import AuthSession
from nomarr.helpers.time_helper import now_s

logger = logging.getLogger(__name__)
if TYPE_CHECKING:
    from pathlib import Path

    from nomarr.persistence.db import Database
SESSION_TIMEOUT_SECONDS = 86400
_CLIENT_CREDENTIAL_PREFIX = "nmc1"
_session_cache: dict[str, float] = {}


def _digest(value: str) -> str:
    """The stored verifier of a high-entropy secret: SHA-384, as CNSA 2.0 sets for hashes."""
    return hashlib.sha384(value.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class NavidromeEnrolment:
    """What an enrolling plugin receives: its own credential and, if configured, the
    Cloudflare Access service token it needs to reach Nomarr from outside the LAN."""

    client_id: str
    credential: str
    cf_access_client_id: str | None
    cf_access_client_secret: str | None


@dataclass(frozen=True)
class NavidromeClientInfo:
    """An enrolled plugin client, without secrets."""

    client_id: str
    name: str
    created_at: int


class KeyFacade:
    """Service for managing API keys, passwords, and sessions.

    This service requires Database injection at construction time.
    Do NOT construct this service directly in interface layer code.
    Use the application singleton from Application.services["keys"] for server requests,
    or the CLI bootstrap service for standalone commands.
    """

    def __init__(self, db: Database, cf_access_file: Path | None = None) -> None:
        """Initialize the key management service with injected dependencies.

        Args:
            db: Database instance for persistence (injected by Application during startup)

        Note:
            The service is instantiated once per context (server singleton or CLI
            bootstrap), not per request.

        """
        self._db = db
        self._cf_access_file = cf_access_file

    # ------------------------------------------------------------------
    # Public API key
    #
    # Only the key's digest is stored, so the key is shown once, when it is
    # made. There is no key until the admin makes one.
    # ------------------------------------------------------------------

    def has_api_key(self) -> bool:
        """Whether an API key has been made."""
        return self._db.app.get_api_key_digest() is not None

    def verify_api_key(self, presented: str) -> bool:
        """Check a presented key against the stored digest in constant time."""
        digest = self._db.app.get_api_key_digest()
        return digest is not None and hmac.compare_digest(_digest(presented), digest)

    def regenerate_api_key(self) -> str:
        """Make a new API key, replacing any existing one. The only time the key is returned."""
        new_key = secrets.token_urlsafe(32)
        self._db.app.set_api_key_digest(_digest(new_key))
        logger.info("[KeyManagement] API key regenerated.")
        return new_key

    # ------------------------------------------------------------------
    # Navidrome plugin enrolment
    #
    # A plugin's settings are readable by every Navidrome admin, so they must
    # hold no secret. The admin puts a one-time code there instead; the plugin
    # trades it once for its own credential and keeps that in its private store.
    # Codes and credentials are stored only as SHA-384 digests (both are 128+
    # bits of randomness, so a fast hash is enough).
    # ------------------------------------------------------------------

    def create_navidrome_enrolment_code(self) -> tuple[str, int]:
        """Create a one-time enrolment code. Returns ``(code, expires_at)``."""
        code = secrets.token_urlsafe(18)
        expires_at = now_s().value + ENROLMENT_CODE_TTL_SECONDS
        self._db.app.put_navidrome_enrolment_code(_digest(code), expires_at)
        logger.info("[KeyManagement] Navidrome enrolment code created (expires %d).", expires_at)
        return code, expires_at

    def enrol_navidrome_client(self, code: str, name: str) -> NavidromeEnrolment | None:
        """Spend an enrolment code and issue a client credential.

        Returns ``None`` when the code is unknown, already used or expired.
        """
        expires_at = self._db.app.take_navidrome_enrolment_code(_digest(code.strip()))
        if expires_at is None or expires_at < now_s().value:
            logger.warning("[KeyManagement] Navidrome enrolment refused: code unknown, spent or expired.")
            return None
        client_id = secrets.token_hex(8)
        secret = secrets.token_urlsafe(32)
        self._db.app.put_navidrome_client(
            client_id,
            {"secret_hash": _digest(secret), "name": name.strip()[:80], "created_at": now_s().value},
        )
        cf_id, cf_secret = self._cf_access_token()
        logger.info("[KeyManagement] Navidrome client %s (%s) enrolled.", client_id, name)
        return NavidromeEnrolment(
            client_id=client_id,
            credential=f"{_CLIENT_CREDENTIAL_PREFIX}.{client_id}.{secret}",
            cf_access_client_id=cf_id,
            cf_access_client_secret=cf_secret,
        )

    def verify_navidrome_client(self, credential: str) -> bool:
        """Check a client credential issued by :meth:`enrol_navidrome_client`."""
        parts = credential.split(".", 2)
        if len(parts) != 3 or parts[0] != _CLIENT_CREDENTIAL_PREFIX:
            return False
        record = self._db.app.get_navidrome_client(parts[1])
        if record is None:
            return False
        return hmac.compare_digest(_digest(parts[2]), str(record.get("secret_hash", "")))

    def list_navidrome_clients(self) -> list[NavidromeClientInfo]:
        """List enrolled clients, oldest first."""
        clients = [
            NavidromeClientInfo(client_id=cid, name=str(r.get("name", "")), created_at=int(r.get("created_at", 0)))
            for cid, r in self._db.app.list_navidrome_clients().items()
        ]
        return sorted(clients, key=lambda c: (c.created_at, c.client_id))

    def revoke_navidrome_client(self, client_id: str) -> bool:
        """Revoke a client's credential. Returns whether it existed."""
        revoked = self._db.app.delete_navidrome_client(client_id)
        if revoked:
            logger.info("[KeyManagement] Navidrome client %s revoked.", client_id)
        return revoked

    def _cf_access_token(self) -> tuple[str | None, str | None]:
        """Read the Cloudflare Access service token handed to enrolling plugins.

        The file is the JSON Cloudflare returns when the token is created
        (``client_id`` and ``client_secret``, optionally under ``result``).
        No file means no token: plugins on the LAN do not need one.
        """
        if self._cf_access_file is None:
            return None, None
        try:
            data = json.loads(self._cf_access_file.read_text(encoding="utf-8"))
        except OSError, ValueError:
            logger.exception("[KeyManagement] Cannot read the Cloudflare Access token file.")
            return None, None
        data = data.get("result", data)
        cf_id, cf_secret = data.get("client_id"), data.get("client_secret")
        if not cf_id or not cf_secret:
            logger.error("[KeyManagement] Cloudflare Access token file lacks client_id or client_secret.")
            return None, None
        return str(cf_id), str(cf_secret)

    @staticmethod
    def password_problem(password: str) -> str | None:
        """Why a person cannot choose *password*, or ``None`` when they can."""
        return password_problem(password)

    @staticmethod
    def hash_password(password: str) -> str:
        """Hash a password using bcrypt (secure password hashing).

        Args:
            password: Plaintext password

        Returns:
            Bcrypt password hash

        """
        pwd_bytes = password.encode("utf-8")
        if len(pwd_bytes) > MAX_PASSWORD_BYTES:
            msg = f"Password is too long: at most {MAX_PASSWORD_BYTES} bytes are allowed (non-ASCII characters take 2-4 bytes each)"
            raise ValueError(msg)
        salt = bcrypt.gensalt(rounds=12)
        pwd_hash = bcrypt.hashpw(pwd_bytes, salt)
        return str(pwd_hash.decode("utf-8"))

    @staticmethod
    def verify_password(password: str, password_hash: str) -> bool:
        """Verify a password against a stored bcrypt hash.

        Args:
            password: Plaintext password to verify
            password_hash: Stored bcrypt hash

        Returns:
            True if password matches, False otherwise

        """
        try:
            pwd_bytes = password.encode("utf-8")
            hash_bytes = password_hash.encode("utf-8")
            return bool(bcrypt.checkpw(pwd_bytes, hash_bytes))
        except ValueError, AttributeError, ImportError:
            return False

    def get_admin_password_hash(self) -> str:
        """Get admin password hash from DB (raises if not found).

        Returns:
            Password hash string

        Raises:
            RuntimeError: If password not found in database

        """
        password_hash = self._db.app.get_admin_password_hash()
        if not password_hash:
            msg = "Admin password not found in DB. Password should be generated during initialization."
            raise RuntimeError(msg)
        return password_hash

    def get_or_create_admin_password(self, config_password: str | None = None) -> str:
        """Get or create the admin password hash for web UI authentication.

        On first run:
        - If config_password is provided, hash and store it
        - If not provided, generate a random password and log it. It opens the web UI
          only far enough to choose another one, so what the log holds is soon worthless.

        On subsequent runs:
        - Return existing hash from DB (config_password is ignored)

        Args:
            config_password: Optional password from config file

        Returns:
            Plaintext password if auto-generated (for logging), empty string otherwise

        Raises:
            ValueError: ``config_password`` breaks the password rules.

        """
        existing_hash = self._db.app.get_admin_password_hash()
        if existing_hash:
            return ""
        if config_password:
            if problem := password_problem(config_password):
                msg = f"admin_password in the config file cannot be used: {problem}"
                raise ValueError(msg)
            password_hash = self.hash_password(config_password)
            self._db.app.set_admin_password_hash(password_hash)
            logger.info("[KeyManagement] Admin password set from config file.")
            return ""
        random_password = secrets.token_urlsafe(16)
        password_hash = self.hash_password(random_password)
        self._db.app.set_admin_password_generated(True)
        self._db.app.set_admin_password_hash(password_hash)
        logger.warning("[KeyManagement] ========================================")
        logger.warning("[KeyManagement] AUTO-GENERATED ADMIN PASSWORD:")
        logger.warning(f"[KeyManagement]   {random_password}")
        logger.warning("[KeyManagement] ========================================")
        logger.warning("[KeyManagement] Sign in with it once: Nomarr then asks you to choose your own.")
        return random_password

    def reset_admin_password(self, new_password: str) -> None:
        """Reset the admin password and revoke every existing web session.

        Args:
            new_password: New plaintext password

        Raises:
            ValueError: ``new_password`` breaks the password rules; nothing is changed.

        Warning:
            This invalidates all web UI sessions, including sessions persisted
            for restoration after an application restart.

        """
        if problem := password_problem(new_password):
            raise ValueError(problem)
        # The new hash first: a login with the old password can then no longer slip in
        # between revoking the sessions and replacing the password.
        self._db.app.set_admin_password_hash(self.hash_password(new_password))
        self._db.app.set_admin_password_generated(False)
        active_sessions = self._db.app.find_active_sessions(now_s().value)
        if active_sessions:
            self._db.app.delete_sessions(active_sessions)
        _session_cache.clear()
        logger.warning(
            "[KeyManagement] Admin password reset - revoked %d active session(s)",
            len(active_sessions),
        )

    def must_choose_password(self) -> bool:
        """Whether the password is still the generated one, which signs no one in."""
        return self._db.app.is_admin_password_generated()

    def change_admin_password(self, current: str, new: str) -> str | None:
        """Replace the admin password, given the current one; returns a session for the person who did.

        ``None``: *current* is wrong. Every session from before the change ends.

        Raises:
            ValueError: *new* breaks the password rules or is *current*; nothing is changed.

        """
        if not self.verify_password(current, self.get_admin_password_hash()):
            return None
        if new == current:
            msg = "The new password is the same as the current one"
            raise ValueError(msg)
        self.reset_admin_password(new)
        return self.create_session()

    def create_session(self) -> str:
        """Create a new session token with expiry.
        Write-through cache: stores in both memory (fast-path lookup) and DB (persistence).

        Returns:
            Session token string

        """
        session_token = secrets.token_urlsafe(32)
        expiry = now_s().value + SESSION_TIMEOUT_SECONDS
        # Only the digest is kept, in memory and in the database: a dump signs no one in.
        digest = _digest(session_token)
        _session_cache[digest] = expiry
        self._db.app.save_session(AuthSession(token=digest, expires_at=expiry, data={"user": "admin"}))
        logger.info(f"[KeyManagement] Created new session (expires in {SESSION_TIMEOUT_SECONDS}s)")
        return session_token

    def validate_session(self, session_token: str) -> bool:
        """Validate a session token against cache expiry and persisted session state.

        Sessions are held by the token's SHA-384 digest. Cache hits are confirmed
        against persisted active sessions so revocation by
        another process, such as a standalone CLI password reset, takes effect on
        the next request. Cache misses and expired entries return without a DB query.

        Args:
            session_token: Session token to validate

        Returns:
            True if session is valid and not expired, False otherwise

        Note:
            This method accesses the module-level session cache but should only be called
            through service instances to maintain proper architecture boundaries.

        """
        digest = _digest(session_token)
        expiry = _session_cache.get(digest)
        if expiry is None:
            return False
        now = now_s().value
        if now > expiry:
            _session_cache.pop(digest, None)
            return False
        active_sessions = self._db.app.find_active_sessions(now)
        if not any(hmac.compare_digest(session.token, digest) for session in active_sessions):
            _session_cache.pop(digest, None)
            return False
        return True

    def invalidate_session(self, session_token: str) -> None:
        """Invalidate a session (logout).
        Removes from both memory cache and DB.

        Args:
            session_token: Session token to invalidate

        """
        digest = _digest(session_token)
        _session_cache.pop(digest, None)
        self._db.app.delete_session(digest)
        logger.info("[KeyManagement] Session invalidated (logout)")

    def load_sessions_from_db(self) -> int:
        """Load all non-expired sessions from DB into memory cache on startup.

        Returns:
            Number of sessions loaded

        """
        sessions = self._db.app.find_active_sessions(now_s().value)
        _session_cache.update((session.token, session.expires_at) for session in sessions)
        logger.debug(f"[KeyManagement] Loaded {len(sessions)} active session(s) from database")
        return len(sessions)


_sessions = _session_cache
