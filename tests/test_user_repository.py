from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.repositories.contracts import DuplicateUserError
from app.repositories.sqlalchemy_user_repository import SQLAlchemyUserRepository

PLACEHOLDER_HASH = "hash-placeholder"


@pytest.fixture
def users(session_factory: sessionmaker[Session]):
    # Writes are only staged (flushed); closing the session discards them.
    with session_factory() as session:
        yield SQLAlchemyUserRepository(session)


def test_a_stored_user_can_be_found_by_name_and_by_id(users: SQLAlchemyUserRepository) -> None:
    before = datetime.now(UTC) - timedelta(seconds=1)
    created = users.add_user("alice", PLACEHOLDER_HASH, "viewer")

    by_name = users.get_by_username("alice")
    by_id = users.get_by_id(created.id)

    assert by_name == by_id == created
    assert (created.username, created.role, created.is_active) == ("alice", "viewer", True)
    assert created.hashed_password == PLACEHOLDER_HASH
    assert created.created_at.tzinfo is not None
    assert before <= created.created_at <= datetime.now(UTC) + timedelta(seconds=1)


def test_unknown_users_are_none(users: SQLAlchemyUserRepository) -> None:
    assert users.get_by_username("nobody") is None
    assert users.get_by_id(999) is None


def test_a_duplicate_username_is_reported(users: SQLAlchemyUserRepository) -> None:
    users.add_user("alice", PLACEHOLDER_HASH, "viewer")

    with pytest.raises(DuplicateUserError):
        users.add_user("alice", PLACEHOLDER_HASH, "admin")


def test_a_username_must_be_lower_case(users: SQLAlchemyUserRepository) -> None:
    with pytest.raises(ValueError, match="lower case"):
        users.add_user("Alice", PLACEHOLDER_HASH, "viewer")


def test_the_password_hash_can_be_replaced(users: SQLAlchemyUserRepository) -> None:
    created = users.add_user("alice", PLACEHOLDER_HASH, "viewer")

    assert users.set_password_hash("alice", "another-hash") is True

    assert users.get_by_id(created.id).hashed_password == "another-hash"
    assert users.set_password_hash("nobody", "x") is False


def test_an_account_never_prints_its_hash() -> None:
    from app.repositories.contracts import UserAccount

    account = UserAccount(
        id=1,
        username="alice",
        hashed_password="SecretHashSentinel",
        role="viewer",
        is_active=True,
        created_at=datetime.now(UTC),
    )

    assert "SecretHashSentinel" not in repr(account)
    assert "SecretHashSentinel" not in str(account)
