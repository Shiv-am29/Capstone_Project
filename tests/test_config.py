import stat
from pathlib import Path

import pytest

from app.config import (
    DEFAULT_CORS_ORIGINS,
    PROJECT_ROOT,
    SecuritySettings,
    load_cors_origins,
    load_security_settings,
    parse_cors_origins,
)

STRONG_KEY = "k" * 40


def test_a_missing_key_is_generated_saved_privately_and_reused(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"

    first = load_security_settings(env_file, {})
    second = load_security_settings(env_file, {})

    assert len(first.jwt_secret_key) >= 64
    assert env_file.read_text().strip() == f"JWT_SECRET_KEY={first.jwt_secret_key}"
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600  # owner only
    assert second.jwt_secret_key == first.jwt_secret_key


def test_there_is_no_built_in_default_key(tmp_path: Path) -> None:
    keys = {
        load_security_settings(tmp_path / f"{name}.env", {}).jwt_secret_key
        for name in ("a", "b", "c")
    }

    assert len(keys) == 3  # a fixed fallback would make these equal


def test_the_published_placeholder_never_becomes_the_signing_key(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text((PROJECT_ROOT / ".env.example").read_text())

    settings = load_security_settings(env_file, {})

    assert not settings.jwt_secret_key.startswith("<")
    assert len(settings.jwt_secret_key) >= 64
    text = env_file.read_text()
    assert text.count("JWT_SECRET_KEY=") == 1
    assert "DEMO_ADMIN_PASSWORD=<choose" in text  # the other lines are kept


def test_a_key_from_the_environment_wins_and_is_not_written_to_disk(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("JWT_SECRET_KEY=" + "f" * 40 + "\n")

    settings = load_security_settings(env_file, {"JWT_SECRET_KEY": STRONG_KEY})

    assert settings.jwt_secret_key == STRONG_KEY
    assert env_file.read_text() == "JWT_SECRET_KEY=" + "f" * 40 + "\n"


def test_a_key_in_the_env_file_is_used_as_is(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(f"JWT_SECRET_KEY={STRONG_KEY}\n")

    assert load_security_settings(env_file, {}).jwt_secret_key == STRONG_KEY


def test_a_weak_key_stops_start_up_without_echoing_it(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="at least 32 characters") as caught:
        load_security_settings(tmp_path / ".env", {"JWT_SECRET_KEY": "hunter2-too-short"})

    assert "hunter2" not in str(caught.value)


def test_an_unwritable_env_file_still_gives_an_in_memory_key(tmp_path: Path) -> None:
    settings = load_security_settings(tmp_path / "no-such-folder" / ".env", {})

    assert len(settings.jwt_secret_key) >= 64


def test_the_signing_key_is_kept_out_of_repr() -> None:
    settings = SecuritySettings(jwt_secret_key=STRONG_KEY)

    assert STRONG_KEY not in repr(settings)
    assert STRONG_KEY not in str(settings)


def test_token_lifetime_defaults_to_thirty_minutes(tmp_path: Path) -> None:
    settings = load_security_settings(tmp_path / ".env", {"JWT_SECRET_KEY": STRONG_KEY})

    assert settings.access_token_expire_minutes == 30


def test_token_lifetime_can_be_configured(tmp_path: Path) -> None:
    environ = {"JWT_SECRET_KEY": STRONG_KEY, "JWT_EXPIRE_MINUTES": "5"}

    assert load_security_settings(tmp_path / ".env", environ).access_token_expire_minutes == 5


@pytest.mark.parametrize("minutes", ["abc", "0", "-5", "1441", "2.5"])
def test_an_unusable_token_lifetime_stops_start_up(tmp_path: Path, minutes: str) -> None:
    environ = {"JWT_SECRET_KEY": STRONG_KEY, "JWT_EXPIRE_MINUTES": minutes}

    with pytest.raises(ValueError, match="JWT_EXPIRE_MINUTES"):
        load_security_settings(tmp_path / ".env", environ)


def test_cors_defaults_to_the_vite_dev_server_by_name_and_address(tmp_path: Path) -> None:
    assert load_cors_origins(tmp_path / ".env", {}) == DEFAULT_CORS_ORIGINS
    assert set(DEFAULT_CORS_ORIGINS) == {"http://localhost:5173", "http://127.0.0.1:5173"}


def test_cors_origins_can_be_configured_and_are_normalised() -> None:
    assert parse_cors_origins(" https://app.example.com/ , http://localhost:5173 ,") == (
        "https://app.example.com",
        "http://localhost:5173",
    )


@pytest.mark.parametrize(
    "bad",
    [
        "*",
        "http://*.example.com",
        "http://localhost:5173/app",
        "http://localhost:5173?x=1",
        "ftp://example.com",
        "localhost:5173",
        "http://user:pw@example.com",
        "http://localhost:notaport",
        "",
        " , ",
    ],
)
def test_wildcard_and_malformed_cors_origins_are_refused(bad: str) -> None:
    with pytest.raises(ValueError):
        parse_cors_origins(bad)


def test_secrets_stay_out_of_git() -> None:
    ignored = (PROJECT_ROOT / ".gitignore").read_text().splitlines()
    assert ".env" in ignored
    assert "!.env.example" in ignored

    # The tracked example holds placeholders only, never a usable value.
    for line in (PROJECT_ROOT / ".env.example").read_text().splitlines():
        key, separator, value = line.partition("=")
        if separator and not line.startswith("#") and key in {
            "JWT_SECRET_KEY",
            "DEMO_ADMIN_PASSWORD",
            "DEMO_VIEWER_PASSWORD",
        }:
            assert value.startswith("<") and value.endswith(">"), line
