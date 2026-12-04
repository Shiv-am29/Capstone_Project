"""Password hashing (Argon2) and access-token signing (HS256 JWT).

The two solve different problems:

* **Hashing** protects a *stored* secret. The database keeps only an Argon2 hash of each
  password. A hash is one-way, salted and deliberately slow, so a stolen database does
  not reveal passwords and each guess is expensive. It is checked once, at login.
* **Signing** protects a *claim in transit*. After login the server hands out a JWT that
  says "this is user 7 until 10:30". The HMAC signature, made with the server's secret
  key, lets the server see later that it issued the token and that nobody edited it.
  Nothing secret is hidden: a JWT's payload is readable by anyone, so it holds only the
  user id and the issue/expiry times.
"""

import re
import secrets
from datetime import UTC, datetime, timedelta
from functools import cache

import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import PwdlibError
from pwdlib.hashers.argon2 import Argon2Hasher

from app.config import (
    JWT_ALGORITHM,
    MAX_PASSWORD_LENGTH,
    MIN_PASSWORD_LENGTH,
    SecuritySettings,
)

# Argon2 only: a stored hash in any other format is treated as "does not match".
_password_hash = PasswordHash((Argon2Hasher(),))

MAX_TOKEN_LENGTH = 2048  # real tokens are about 150 characters; refuse huge input early
REQUIRED_CLAIMS = ["sub", "iat", "exp"]
# Exactly what create_access_token writes: a positive integer without sign, padding or
# underscores, small enough for SQLite's 64-bit integer.
_USER_ID = re.compile(r"[1-9][0-9]{0,17}")


class PasswordPolicyError(ValueError):
    """A password is too short or too long for a new account."""


class InvalidAccessTokenError(Exception):
    """The token is malformed, forged, expired or lacks a required claim.

    It deliberately does not say which, so callers cannot leak the difference.
    """


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    try:
        return _password_hash.verify(password, hashed_password)
    except PwdlibError:
        # A malformed, truncated or unsupported stored hash is simply "no match".
        return False


@cache
def dummy_password_hash() -> str:
    """A real hash of a throw-away password.

    Verifying against it costs as much as verifying a real account, so a login for an
    unknown username takes about as long as one for a known username with a wrong
    password. Response time then does not reveal which usernames exist.
    """
    return hash_password(secrets.token_urlsafe(32))


def validate_new_password(password: str) -> None:
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise PasswordPolicyError(
            f"A password must be {MIN_PASSWORD_LENGTH}-{MAX_PASSWORD_LENGTH} characters long."
        )


def create_access_token(
    user_id: int, settings: SecuritySettings, *, now: datetime | None = None
) -> str:
    """Sign a token for `user_id`. The role is not included: it is read from the
    database on every request, so a role change or a deactivation applies at once."""
    issued_at = now or datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "iat": issued_at,
        "exp": issued_at + timedelta(minutes=settings.access_token_expire_minutes),
    }
    return jwt.encode(claims, settings.jwt_secret_key, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str, settings: SecuritySettings) -> int:
    """Return the user id in a valid token, or raise InvalidAccessTokenError.

    The algorithm is fixed by us, never read from the token, so `alg: none` and
    algorithm-confusion tokens are refused. The signature, `exp` and `iat` are checked
    and `sub`, `iat` and `exp` must all be present.
    """
    if not token or len(token) > MAX_TOKEN_LENGTH:
        raise InvalidAccessTokenError
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[JWT_ALGORITHM],
            options={"require": REQUIRED_CLAIMS},
        )
    except jwt.PyJWTError as exc:
        raise InvalidAccessTokenError from exc
    subject = claims["sub"]
    if not _USER_ID.fullmatch(subject):
        raise InvalidAccessTokenError
    return int(subject)
