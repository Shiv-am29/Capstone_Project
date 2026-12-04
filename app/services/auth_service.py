"""Authentication rules: who may sign in and whom an access token belongs to.

No HTTP and no storage details live here; the repository and the routes provide those.
"""

import structlog

from app.config import SecuritySettings
from app.repositories.contracts import UserAccount, UserRepository
from app.schemas import TokenResponse, UserResponse
from app.security import (
    InvalidAccessTokenError,
    create_access_token,
    decode_access_token,
    dummy_password_hash,
    verify_password,
)

logger = structlog.get_logger("netpulse.auth")


class AuthenticationError(Exception):
    """Base of the 401 errors.

    `reason` is a short code for the log only; it never reaches the client, which gets
    the same generic message whatever went wrong.
    """

    def __init__(self, reason: str, user_id: int | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.user_id = user_id


class InvalidCredentialsError(AuthenticationError):
    """A username and password pair was refused at login."""


class InvalidTokenError(AuthenticationError):
    """An access token was missing, invalid, expired or belongs to a user who may not sign in."""


class PermissionDeniedError(Exception):
    """A signed-in user does not have the role an operation needs (HTTP 403)."""

    def __init__(self, user_id: int, role: str, required_role: str) -> None:
        super().__init__(f"{role} may not perform an operation that needs {required_role}")
        self.user_id = user_id
        self.role = role
        self.required_role = required_role


def to_user_response(account: UserAccount) -> UserResponse:
    """The only way an account leaves the service: without its password hash."""
    return UserResponse(
        id=account.id,
        username=account.username,
        role=account.role,
        is_active=account.is_active,
        created_at=account.created_at,
    )


class AuthService:
    def __init__(self, users: UserRepository, settings: SecuritySettings) -> None:
        self._users = users
        self._settings = settings

    def login(self, username: str, password: str) -> TokenResponse:
        account = self._users.get_by_username(username)
        # Every attempt costs one Argon2 verification, even for an unknown username, so
        # the response time does not reveal which usernames exist.
        stored_hash = account.hashed_password if account else dummy_password_hash()
        password_matches = verify_password(password, stored_hash)

        if account is None:
            # No user_id and no username: a mistyped password in the username field
            # must not end up in the log.
            raise InvalidCredentialsError("unknown_user")
        if not password_matches:
            raise InvalidCredentialsError("wrong_password", user_id=account.id)
        if not account.is_active:
            # Checked after the password so an inactive account is indistinguishable
            # from a wrong password.
            raise InvalidCredentialsError("inactive_user", user_id=account.id)

        logger.info("login_succeeded", user_id=account.id, role=account.role)
        return TokenResponse(
            access_token=create_access_token(account.id, self._settings),
            expires_in=self._settings.access_token_expire_minutes * 60,
        )

    def authenticate_token(self, token: str) -> UserResponse:
        """The current user for a valid token.

        The user and their role are read from the database on every call, so a
        deactivated or deleted user, or a changed role, takes effect immediately.
        """
        try:
            user_id = decode_access_token(token, self._settings)
        except InvalidAccessTokenError:
            raise InvalidTokenError("invalid_token") from None

        account = self._users.get_by_id(user_id)
        if account is None:
            raise InvalidTokenError("unknown_user", user_id=user_id)
        if not account.is_active:
            raise InvalidTokenError("inactive_user", user_id=user_id)
        return to_user_response(account)
