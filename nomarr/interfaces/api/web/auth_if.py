"""Authentication endpoints for web UI."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPBearer
from pydantic import BaseModel

from nomarr.helpers.request_throttle import FailureThrottle, client_key, trusted_proxies
from nomarr.interfaces.api.auth import (
    create_session,
    get_admin_password_hash,
    invalidate_session,
    verify_password,
    verify_session,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/authentication", tags=["Authentication"])
_login_throttle = FailureThrottle(limit=5, window_s=60.0)


class LoginRequest(BaseModel):
    password: str


class LoginResponse(BaseModel):
    session_token: str
    expires_in: int


class LogoutResponse(BaseModel):
    status: str


@router.post("/login", response_model=LoginResponse)
async def login(request: LoginRequest, http_request: Request):
    """Authenticate with admin password and receive a session token."""
    client = client_key(
        http_request.client.host if http_request.client else None,
        http_request.headers.get("x-forwarded-for"),
        trusted_proxies(),
    )
    wait = _login_throttle.retry_after(client)
    if wait:
        logger.warning("[Web UI] Login throttled for %s", client)
        raise HTTPException(status_code=429, detail="Too many failed logins", headers={"Retry-After": str(wait)})
    try:
        password_hash = get_admin_password_hash()
    except RuntimeError as e:
        logger.exception(f"[Web UI] Admin password not initialized: {e}")
        raise HTTPException(status_code=500, detail="Admin authentication not configured") from None
    if not verify_password(request.password, password_hash):
        _login_throttle.record_failure(client)
        logger.warning("[Web UI] Failed login attempt")
        raise HTTPException(status_code=403, detail="Invalid password")
    session_token = create_session()
    logger.info("[Web UI] New session created")
    return LoginResponse(session_token=session_token, expires_in=86400)


@router.post("/logout", response_model=LogoutResponse, dependencies=[Depends(verify_session)])
async def logout(request: Request, _: None = Depends(verify_session)):
    """Invalidate the current session token (logout)."""
    auth = await HTTPBearer(auto_error=False)(request)
    if auth:
        invalidate_session(auth.credentials)
    return LogoutResponse(status="logged_out")
