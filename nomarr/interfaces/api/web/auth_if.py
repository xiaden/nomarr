"""Authentication endpoints for web UI."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPBearer
from pydantic import BaseModel

from nomarr.helpers.request_throttle import FailureThrottle, client_key, trusted_proxies
from nomarr.interfaces.api.auth import (
    change_admin_password,
    create_session,
    get_admin_password_hash,
    invalidate_session,
    must_choose_password,
    verify_password,
    verify_session,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/authentication", tags=["Authentication"])
_login_throttle = FailureThrottle(limit=5, window_s=60.0)


class LoginRequest(BaseModel):
    password: str


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str


class LoginResponse(BaseModel):
    session_token: str
    expires_in: int


class LogoutResponse(BaseModel):
    status: str


def _throttled_client(http_request: Request) -> str:
    """The client's throttle key; refuses it (429) after too many wrong passwords."""
    client = client_key(
        http_request.client.host if http_request.client else None,
        http_request.headers.get("x-forwarded-for"),
        trusted_proxies(),
    )
    wait = _login_throttle.retry_after(client)
    if wait:
        logger.warning("[Web UI] Login throttled for %s", client)
        raise HTTPException(status_code=429, detail="Too many failed logins", headers={"Retry-After": str(wait)})
    return client


def _refuse_password(client: str) -> HTTPException:
    _login_throttle.record_failure(client)
    logger.warning("[Web UI] Failed login attempt from %s", client)
    return HTTPException(status_code=403, detail="Invalid password")


@router.post("/login", response_model=LoginResponse)
async def login(request: LoginRequest, http_request: Request):
    """Authenticate with the admin password and receive a session token.

    409: the password is right but still the one Nomarr generated; choose another with ``/password`` first.
    """
    client = _throttled_client(http_request)
    try:
        password_hash = get_admin_password_hash()
    except RuntimeError as e:
        logger.exception(f"[Web UI] Admin password not initialized: {e}")
        raise HTTPException(status_code=500, detail="Admin authentication not configured") from None
    if not verify_password(request.password, password_hash):
        raise _refuse_password(client)
    if must_choose_password():
        raise HTTPException(status_code=409, detail="Choose your own password first")
    session_token = create_session()
    logger.info("[Web UI] New session created")
    return LoginResponse(session_token=session_token, expires_in=86400)


@router.post("/password", response_model=LoginResponse)
async def change_password(request: PasswordChangeRequest, http_request: Request):
    """Change the admin password, given the current one, and sign in with a new session.

    The current password is the credential, so this works without a session (the first sign-in needs that)
    and counts wrong ones together with ``/login``. Every earlier session ends.
    """
    client = _throttled_client(http_request)
    try:
        session_token = change_admin_password(request.current_password, request.new_password)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    if session_token is None:
        raise _refuse_password(client)
    return LoginResponse(session_token=session_token, expires_in=86400)


@router.post("/logout", response_model=LogoutResponse, dependencies=[Depends(verify_session)])
async def logout(request: Request, _: None = Depends(verify_session)):
    """Invalidate the current session token (logout)."""
    auth = await HTTPBearer(auto_error=False)(request)
    if auth:
        invalidate_session(auth.credentials)
    return LogoutResponse(status="logged_out")
