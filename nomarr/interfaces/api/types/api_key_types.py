"""Pydantic response models for API key endpoints."""

from pydantic import BaseModel, Field


class ApiKeyResponse(BaseModel):
    """Response containing the Nomarr API key."""

    api_key: str = Field(..., description="The API key for external integrations")


class NavidromeEnrolmentCodeResponse(BaseModel):
    """A one-time code for the Navidrome plugin's enrolment_code setting."""

    code: str = Field(..., description="Paste into the plugin's enrolment_code setting; single use")
    expires_at: int = Field(..., description="Unix time after which the code is refused")


class NavidromeClientResponse(BaseModel):
    """An enrolled Navidrome plugin client (no secret)."""

    client_id: str
    name: str
    created_at: int
