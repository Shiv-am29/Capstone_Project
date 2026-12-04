import base64
import json
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.config import SecuritySettings
from app.security import (
    MAX_TOKEN_LENGTH,
    InvalidAccessTokenError,
    PasswordPolicyError,
    create_access_token,
    decode_access_token,
    dummy_password_hash,
    hash_password,
    validate_new_password,
    verify_password,
)

SETTINGS = SecuritySettings(jwt_secret_key="s" * 64)
OTHER_SETTINGS = SecuritySettings(jwt_secret_key="o" * 64)


def claims_of(token: str) -> dict:
    """The payload of a token, read WITHOUT verifying it (a JWT payload is public)."""
    return jwt.decode(token, options={"verify_signature": False})


def signed(claims: dict, *, key: str = SETTINGS.jwt_secret_key, algorithm: str = "HS256") -> str:
    return jwt.encode(claims, key, algorithm=algorithm)


def good_claims() -> dict:
    now = datetime.now(UTC)
    return {"sub": "7", "iat": now, "exp": now + timedelta(minutes=5)}


# --- password hashing ------------------------------------------------------------------


def test_hash_is_salted_argon2id_and_not_the_password() -> None:
    first = hash_password("a-long-enough-password")
    second = hash_password("a-long-enough-password")

    assert first.startswith("$argon2id$")
    assert "a-long-enough-password" not in first
    assert first != second  # a fresh random salt each time


def test_verify_password_accepts_only_the_right_password() -> None:
    hashed = hash_password("a-long-enough-password")

    assert verify_password("a-long-enough-password", hashed) is True
    assert verify_password("a-long-enough-passwore", hashed) is False
    assert verify_password("", hashed) is False


@pytest.mark.parametrize(
    "stored",
    [
        "",
        "not-a-hash",
        "$argon2id$v=19$m=65536,t=3,p=4$AAAA$BBBB",  # right prefix, corrupt body
        "$2b$12$abcdefghijklmnopqrstuuABCDEFGHIJKLMNOPQRSTUVWXYZ012345",  # another scheme
    ],
)
def test_a_malformed_stored_hash_is_no_match_not_an_error(stored: str) -> None:
    assert verify_password("anything", stored) is False


def test_dummy_hash_is_a_real_hash_that_matches_nothing() -> None:
    dummy = dummy_password_hash()

    assert dummy.startswith("$argon2id$")
    assert dummy_password_hash() == dummy  # computed once per process
    assert verify_password("anything", dummy) is False


@pytest.mark.parametrize("length", [12, 13, 128])
def test_passwords_of_acceptable_length_pass_the_policy(length: int) -> None:
    validate_new_password("p" * length)


@pytest.mark.parametrize("length", [0, 1, 11, 129])
def test_passwords_outside_the_length_policy_are_refused(length: int) -> None:
    with pytest.raises(PasswordPolicyError):
        validate_new_password("p" * length)


def test_policy_error_does_not_contain_the_password() -> None:
    with pytest.raises(PasswordPolicyError) as caught:
        validate_new_password("secret")

    assert "secret" not in str(caught.value)


# --- access tokens ---------------------------------------------------------------------


def test_token_holds_only_subject_issue_time_and_expiry() -> None:
    token = create_access_token(7, SETTINGS)
    claims = claims_of(token)

    assert set(claims) == {"sub", "iat", "exp"}  # in particular, no role
    assert claims["sub"] == "7"
    assert claims["exp"] - claims["iat"] == 30 * 60
    assert jwt.get_unverified_header(token)["alg"] == "HS256"


def test_a_fresh_token_decodes_to_its_user_id() -> None:
    assert decode_access_token(create_access_token(7, SETTINGS), SETTINGS) == 7


def test_lifetime_follows_the_configured_minutes() -> None:
    short = SecuritySettings(jwt_secret_key="s" * 64, access_token_expire_minutes=5)

    claims = claims_of(create_access_token(1, short))

    assert claims["exp"] - claims["iat"] == 5 * 60


def test_token_is_valid_just_inside_its_lifetime_and_rejected_just_after() -> None:
    now = datetime.now(UTC)

    inside = create_access_token(7, SETTINGS, now=now - timedelta(minutes=29))
    expired = create_access_token(7, SETTINGS, now=now - timedelta(minutes=31))

    assert decode_access_token(inside, SETTINGS) == 7
    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(expired, SETTINGS)


def test_token_signed_with_another_key_is_rejected() -> None:
    forged = create_access_token(7, OTHER_SETTINGS)

    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(forged, SETTINGS)


def test_token_with_an_edited_payload_is_rejected() -> None:
    header, payload, signature = create_access_token(7, SETTINGS).split(".")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    claims["sub"] = "1"  # become another user, keeping the old signature
    edited = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()

    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(f"{header}.{edited}.{signature}", SETTINGS)


def test_unsigned_alg_none_token_is_rejected() -> None:
    unsigned = jwt.encode(good_claims(), None, algorithm="none")

    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(unsigned, SETTINGS)


def test_token_signed_with_a_different_algorithm_is_rejected() -> None:
    other_algorithm = signed(good_claims(), algorithm="HS512")

    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(other_algorithm, SETTINGS)


@pytest.mark.parametrize("missing", ["sub", "iat", "exp"])
def test_token_missing_a_required_claim_is_rejected(missing: str) -> None:
    claims = good_claims()
    del claims[missing]

    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(signed(claims), SETTINGS)


@pytest.mark.parametrize(
    "subject",
    [7, "abc", "", "7.5", None, "1_0", "-1", "+1", "01", " 1", "1 ", "1e3", "٣", "0", "9" * 19],
)
def test_token_whose_subject_is_not_a_user_id_is_rejected(subject: object) -> None:
    claims = good_claims() | {"sub": subject}

    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(signed(claims), SETTINGS)


def test_token_issued_in_the_future_is_rejected() -> None:
    later = datetime.now(UTC) + timedelta(hours=1)

    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(create_access_token(7, SETTINGS, now=later), SETTINGS)


@pytest.mark.parametrize(
    "token", ["", " ", "not.a.jwt", "a.b.c", "x" * (MAX_TOKEN_LENGTH + 1), "Bearer abc"]
)
def test_garbage_and_oversized_tokens_are_rejected(token: str) -> None:
    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(token, SETTINGS)
