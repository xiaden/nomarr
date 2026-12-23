"""Pydantic response models for API key endpoints."""

from pydantic import BaseModel, Field


class ApiKeyResponse(BaseModel):
    """A newly made Nomarr API key: the only time the key is sent."""

    api_key: str = Field(..., description="The API key for external integrations; shown once")


class ApiKeyStatusResponse(BaseModel):
    """Whether an API key exists. The key itself is never sent again."""

    is_set: bool = Field(..., description="True once a key has been made")


class NavidromeEnrolmentCodeResponse(BaseModel):
    """A one-time code for the Navidrome plugin's enrolment_code setting."""

    code: str = Field(..., description="Paste into the plugin's enrolment_code setting; single use")
    expires_at: int = Field(..., description="Unix time after which the code is refused")


class NavidromeClientResponse(BaseModel):
    """An enrolled Navidrome plugin client (no secret)."""

    client_id: str
    name: str
    created_at: int
