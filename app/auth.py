"""FastAPI dependencies that decide who is calling and what they may do.

`get_current_user` answers "who?" (401 if no valid token) and `require_admin` answers
"may they?" (403 if not an admin). Both read the user from the database on every
request, so deactivating a user or changing a role applies at once.
"""

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.dependencies import get_auth_service
from app.schemas import UserResponse
from app.services.auth_service import (
    AuthService,
    InvalidTokenError,
    PermissionDeniedError,
)

# auto_error=False: a missing or malformed header is reported by our own 401 handler, so
# every authentication failure has one body, one header and one log event.
bearer_scheme = HTTPBearer(
    auto_error=False,
    description="Paste the access_token returned by POST /auth/login.",
)


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> UserResponse:
    if credentials is None:
        raise InvalidTokenError("missing_token")
    return service.authenticate_token(credentials.credentials)


CurrentUser = Annotated[UserResponse, Depends(get_current_user)]


def require_admin(user: CurrentUser) -> UserResponse:
    if user.role != "admin":
        raise PermissionDeniedError(user.id, user.role, required_role="admin")
    return user


AdminUser = Annotated[UserResponse, Depends(require_admin)]
