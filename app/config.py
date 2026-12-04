"""Settings for paginated device listing, the analytics endpoint and security."""

import os
import secrets
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

import structlog
from dotenv import dotenv_values, set_key

DEFAULT_PAGE_SIZE = 10  # used when GET /devices has an offset but no limit
MAX_PAGE_SIZE = 100  # largest accepted `limit`
MAX_DEVICE_ID_LENGTH = 64  # longest device_id accepted when registering a device
MAX_DEVICE_NAME_LENGTH = 100  # longest device name accepted when registering a device

REPEATED_ALERT_THRESHOLD = 2  # a device with this many alerts or more is a repeat offender
LATEST_ALERT_LIMIT = 5  # latest-alert cards returned by GET /analytics/devices

# --- Security ---------------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"  # git-ignored; .env.example lists the placeholders

JWT_ALGORITHM = "HS256"  # fixed: a token signed with any other algorithm is rejected
DEFAULT_ACCESS_TOKEN_EXPIRE_MINUTES = 30
MAX_ACCESS_TOKEN_EXPIRE_MINUTES = 24 * 60
MIN_JWT_SECRET_LENGTH = 32
MIN_PASSWORD_LENGTH = 12  # enforced when an account is created (the seed script)
MAX_PASSWORD_LENGTH = 128  # also the cap on a login attempt, which bounds hashing work
# The Vite dev server, reached by name or by loopback address.
DEFAULT_CORS_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")

logger = structlog.get_logger("netpulse.config")


@dataclass(frozen=True)
class SecuritySettings:
    # repr=False keeps the signing key out of tracebacks, logs and debugger output.
    jwt_secret_key: str = field(repr=False)
    cors_origins: tuple[str, ...] = DEFAULT_CORS_ORIGINS
    access_token_expire_minutes: int = DEFAULT_ACCESS_TOKEN_EXPIRE_MINUTES

    def __post_init__(self) -> None:
        if len(self.jwt_secret_key) < MIN_JWT_SECRET_LENGTH:
            raise ValueError(
                f"JWT_SECRET_KEY must be at least {MIN_JWT_SECRET_LENGTH} characters long."
            )
        if not 1 <= self.access_token_expire_minutes <= MAX_ACCESS_TOKEN_EXPIRE_MINUTES:
            raise ValueError(
                "JWT_EXPIRE_MINUTES must be between 1 and "
                f"{MAX_ACCESS_TOKEN_EXPIRE_MINUTES}."
            )


def _is_placeholder(value: str) -> bool:
    # .env.example uses <angle-bracket> placeholders. Copying it unchanged must never
    # turn the published placeholder text into the signing key.
    return value.startswith("<") and value.endswith(">")


def _setting(
    name: str, environ: Mapping[str, str], file_values: Mapping[str, str | None]
) -> str | None:
    """The process environment wins over .env; blanks and placeholders count as unset."""
    for source in (environ, file_values):
        value = (source.get(name) or "").strip()
        if value and not _is_placeholder(value):
            return value
    return None


def parse_cors_origins(raw: str) -> tuple[str, ...]:
    """Turn 'http://a:1, http://b:2' into validated origins; wildcards are refused."""
    origins: list[str] = []
    for item in raw.split(","):
        origin = item.strip().rstrip("/")
        if not origin:
            continue
        parts = urlsplit(origin)
        try:
            parts.port  # noqa: B018  (raises ValueError for a non-numeric port)
            valid = (
                parts.scheme in ("http", "https")
                and bool(parts.hostname)
                and "*" not in origin
                and not (parts.path or parts.query or parts.fragment)
                and not (parts.username or parts.password)
            )
        except ValueError:
            valid = False
        if not valid:
            raise ValueError(
                f"CORS_ORIGINS contains an invalid origin: {item.strip()!r}. "
                "Use scheme://host[:port] such as http://localhost:5173; '*' is not allowed."
            )
        origins.append(origin)
    if not origins:
        raise ValueError("CORS_ORIGINS must list at least one origin.")
    return tuple(dict.fromkeys(origins))


def _read_sources(
    env_file: Path, environ: Mapping[str, str] | None
) -> tuple[Mapping[str, str], Mapping[str, str | None]]:
    file_values = dotenv_values(env_file) if env_file.is_file() else {}
    return (os.environ if environ is None else environ), file_values


def load_cors_origins(
    env_file: Path = ENV_FILE, environ: Mapping[str, str] | None = None
) -> tuple[str, ...]:
    environ, file_values = _read_sources(env_file, environ)
    raw = _setting("CORS_ORIGINS", environ, file_values)
    return DEFAULT_CORS_ORIGINS if raw is None else parse_cors_origins(raw)


def read_setting(
    name: str, env_file: Path = ENV_FILE, environ: Mapping[str, str] | None = None
) -> str | None:
    """One setting from the environment or .env; blank and <placeholder> values are None."""
    environ, file_values = _read_sources(env_file, environ)
    return _setting(name, environ, file_values)


def _generate_and_save_secret(env_file: Path) -> str:
    secret = secrets.token_urlsafe(64)
    saved = False
    try:
        set_key(env_file, "JWT_SECRET_KEY", secret, quote_mode="never")
        env_file.chmod(0o600)  # owner-only; best effort on platforms without POSIX modes
        saved = True
    except OSError:
        # Read-only checkout: keep the key for this process. Tokens stop working on the
        # next start, which is safe; set JWT_SECRET_KEY yourself to keep them.
        pass
    logger.info("jwt_secret_generated", saved_to_env_file=saved)
    return secret


def load_security_settings(
    env_file: Path = ENV_FILE, environ: Mapping[str, str] | None = None
) -> SecuritySettings:
    """Read the security settings, creating a signing key on first use.

    There is deliberately no built-in default key: an unset key is replaced by a random
    one that is saved to the ignored .env file, and a key that is too short stops the
    app from starting instead of being used.
    """
    environ, file_values = _read_sources(env_file, environ)

    secret = _setting("JWT_SECRET_KEY", environ, file_values)
    if secret is None:
        secret = _generate_and_save_secret(env_file)

    raw_minutes = _setting("JWT_EXPIRE_MINUTES", environ, file_values)
    try:
        minutes = (
            DEFAULT_ACCESS_TOKEN_EXPIRE_MINUTES if raw_minutes is None else int(raw_minutes)
        )
    except ValueError:
        raise ValueError("JWT_EXPIRE_MINUTES must be a whole number of minutes.") from None

    return SecuritySettings(
        jwt_secret_key=secret,
        cors_origins=load_cors_origins(env_file, environ),
        access_token_expire_minutes=minutes,
    )


@lru_cache
def get_security_settings() -> SecuritySettings:
    """Loaded on first use, not at import, so importing the app never writes a file."""
    return load_security_settings()


@lru_cache
def get_cors_origins() -> tuple[str, ...]:
    return load_cors_origins()
