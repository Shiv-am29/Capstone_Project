"""Request and response bodies of the authentication API.

No model here has a password-hash field, so a hash cannot be serialised by accident.
"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints

from app.config import MAX_PASSWORD_LENGTH

UserRole = Literal["admin", "viewer"]

# Names are compared in lower case, so "Admin" and "admin" are the same account.
Username = Annotated[
    str,
    StringConstraints(strip_whitespace=True, to_lower=True, min_length=1, max_length=64),
]


class LoginRequest(BaseModel):
    model_config = ConfigDict(
        # An unexpected field (for example "role") is an error, never silently ignored.
        extra="forbid",
        json_schema_extra={
            "examples": [{"username": "admin", "password": "<the password you configured>"}]
        },
    )

    username: Username
    # Spaces can be part of a password, so it is never stripped. SecretStr keeps it out
    # of repr(), model_dump() and logs. The length cap bounds the work done per attempt.
    password: SecretStr = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)


class UserResponse(BaseModel):
    """The safe view of a user: who they are and what they may do, never a credential."""

    id: int
    username: str
    role: UserRole
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Seconds until the access token expires.")
