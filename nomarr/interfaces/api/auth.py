"""Authentication logic for the FastAPI application.
Thin wrapper around KeyFacade for FastAPI dependency injection.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import cast

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from nomarr.facades.keys import KeyFacade
from nomarr.helpers.time_helper import now_s

auth_scheme = HTTPBearer(auto_error=False)


def get_key_service() -> KeyFacade:
    """Get the KeyFacade singleton instance."""
    from nomarr.app import application

    if "keys" not in application.services:
        msg = "KeyFacade not initialized"
        raise RuntimeError(msg)
    return cast("KeyFacade", application.services["keys"])


async def verify_key(creds: HTTPAuthorizationCredentials = Depends(auth_scheme)) -> None:
    """Verify API key using KeyFacade."""
    if creds is None:
        raise HTTPException(status_code=401, detail="Missing Authorization header")
    token = creds.credentials.strip()

    key_service = get_key_service()
    api_key = key_service.get_api_key()

    if api_key is None:
        raise HTTPException(status_code=500, detail="API key not initialized")
    if not hmac.compare_digest(token, api_key):
        raise HTTPException(status_code=403, detail="Invalid API key")


async def verify_navidrome_access(creds: HTTPAuthorizationCredentials | None = Depends(auth_scheme)) -> None:
    """Accept the Nomarr API key or an enrolled Navidrome plugin credential."""
    if creds is None:
        raise HTTPException(status_code=401, detail="Missing Authorization header")
    token = creds.credentials.strip()
    key_service = get_key_service()
    api_key = key_service.get_api_key()
    if api_key is not None and hmac.compare_digest(token, api_key):
        return
    if key_service.verify_navidrome_client(token):
        return
    raise HTTPException(status_code=403, detail="Invalid credential")


async def verify_session(creds: HTTPAuthorizationCredentials = Depends(auth_scheme)) -> None:
    """Verify session token using the singleton KeyFacade instance."""
    if creds is None:
        raise HTTPException(status_code=401, detail="Missing Authorization header")
    token = creds.credentials.strip()

    key_service = get_key_service()
    if not key_service.validate_session(token):
        # 401, not 403: the caller is no longer authenticated, and the UI signs out on 401.
        raise HTTPException(status_code=401, detail="Invalid or expired session")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a password against a hash. Pure utility function - stateless."""
    return KeyFacade.verify_password(password, password_hash)


def get_admin_password_hash() -> str:
    """Get admin password hash from KeyFacade."""
    return get_key_service().get_admin_password_hash()


def create_session() -> str:
    """Create a new session using the singleton KeyFacade instance."""
    return get_key_service().create_session()


def validate_session(session_token: str) -> bool:
    """Validate a session token via KeyFacade."""
    return get_key_service().validate_session(session_token)


def invalidate_session(session_token: str) -> None:
    """Invalidate a session using the singleton KeyFacade instance."""
    get_key_service().invalidate_session(session_token)


def load_sessions_from_db() -> int:
    """Load sessions from database using KeyFacade."""
    return get_key_service().load_sessions_from_db()


# Export session cache for backward compatibility with tests


# ── Play links ─────────────────────────────────────────────────────────
# The browser's <audio> element cannot send the session header, so the web UI
# asks (with its session) for a short-lived signed link and plays that. The key
# lives only in this process: links stop working on restart and the UI simply
# asks for a new one.
PLAY_LINK_SECONDS = 6 * 60 * 60
_PLAY_LINK_KEY = secrets.token_bytes(32)


def _play_signature(file_id: str, expires: int) -> str:
    message = f"{file_id}:{expires}".encode()
    return hmac.new(_PLAY_LINK_KEY, message, hashlib.sha256).hexdigest()


def sign_play_link(file_id: str, *, now: float | None = None) -> tuple[int, str]:
    """Expiry (unix seconds) and signature that let *file_id* be streamed until then."""
    expires = int(now if now is not None else now_s().value) + PLAY_LINK_SECONDS
    return expires, _play_signature(file_id, expires)


async def verify_play_link(file_id: str, exp: int | None = None, sig: str | None = None) -> None:
    """FastAPI dependency: the request carries an unexpired signature for this file."""
    if exp is None or sig is None:
        raise HTTPException(status_code=401, detail="Missing play link")
    if exp < now_s().value or not hmac.compare_digest(sig, _play_signature(file_id, exp)):
        raise HTTPException(status_code=403, detail="Play link is invalid or has expired")
