from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.schemas import LoginRequest, TokenResponse, UserResponse

SECRET = "correct horse battery staple"


def test_login_request_trims_and_lowercases_the_username_but_keeps_the_password() -> None:
    request = LoginRequest(username="  AdMiN  ", password="  spaces matter  ")

    assert request.username == "admin"
    assert request.password.get_secret_value() == "  spaces matter  "


def test_login_request_never_prints_the_password() -> None:
    request = LoginRequest(username="admin", password=SECRET)

    for text in (
        repr(request),
        str(request),
        str(request.model_dump()),
        request.model_dump_json(),
    ):
        assert SECRET not in text


@pytest.mark.parametrize(
    "payload",
    [
        {"username": "   ", "password": "x"},
        {"username": "", "password": "x"},
        {"username": "u" * 65, "password": "x"},
        {"username": "admin", "password": ""},
        {"username": "admin", "password": "p" * 129},
        {"username": "admin", "password": 12345},
        {"username": "admin"},
        {"password": "x"},
        # Anything beyond the two credentials, such as a role, is refused outright.
        {"username": "admin", "password": "x", "role": "admin"},
    ],
)
def test_login_request_rejects_unusable_input(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError) as caught:
        LoginRequest(**payload)

    assert caught.value.error_count() == 1


def test_user_response_cannot_carry_a_password_hash() -> None:
    stored_record = {
        "id": 1,
        "username": "alice",
        "role": "viewer",
        "is_active": True,
        "created_at": datetime(2026, 12, 1, 12, 0, tzinfo=UTC),
        "hashed_password": "hash-placeholder",
    }

    user = UserResponse.model_validate(stored_record)

    assert set(user.model_dump()) == {"id", "username", "role", "is_active", "created_at"}
    assert "hash-placeholder" not in user.model_dump_json()


def test_user_response_only_accepts_known_roles() -> None:
    with pytest.raises(ValidationError):
        UserResponse(
            id=1,
            username="alice",
            role="superuser",
            is_active=True,
            created_at=datetime(2026, 12, 1, tzinfo=UTC),
        )


def test_token_response_is_a_bearer_token_with_an_expiry() -> None:
    token = TokenResponse(access_token="abc.def.ghi", expires_in=1800)

    assert token.model_dump() == {
        "access_token": "abc.def.ghi",
        "token_type": "bearer",
        "expires_in": 1800,
    }
