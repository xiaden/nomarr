"""Authentication logic for the FastAPI application.
Thin wrapper around KeyFacade for FastAPI dependency injection.
"""

from __future__ import annotations

import hmac
from typing import cast

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from nomarr.facades.keys import KeyFacade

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


async def verify_session(creds: HTTPAuthorizationCredentials = Depends(auth_scheme)) -> None:
    """Verify session token using the singleton KeyFacade instance."""
    if creds is None:
        raise HTTPException(status_code=401, detail="Missing Authorization header")
    token = creds.credentials.strip()

    key_service = get_key_service()
    if not key_service.validate_session(token):
        raise HTTPException(status_code=403, detail="Invalid or expired session")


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
