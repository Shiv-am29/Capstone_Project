from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.auth import CurrentUser
from app.dependencies import get_auth_service
from app.schemas import LoginRequest, TokenResponse, UserResponse
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])
AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]

# Tokens and profiles are per user and must never be stored by a browser cache or proxy.
NO_STORE = "no-store"


@router.post(
    "/login",
    response_model=TokenResponse,
    responses={401: {"description": "Invalid username or password."}},
)
def login(
    credentials: LoginRequest, response: Response, service: AuthServiceDep
) -> TokenResponse:
    """Exchange a username and password for a short-lived access token."""
    response.headers["Cache-Control"] = NO_STORE
    return service.login(credentials.username, credentials.password.get_secret_value())


@router.get(
    "/me",
    response_model=UserResponse,
    responses={401: {"description": "Missing, invalid or expired access token."}},
)
def read_current_user(user: CurrentUser, response: Response) -> UserResponse:
    """Who the access token belongs to; never includes the password hash."""
    response.headers["Cache-Control"] = NO_STORE
    return user
