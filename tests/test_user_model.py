from datetime import UTC, datetime
from typing import get_args

import pytest
from sqlalchemy import Engine, create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.db.database import init_db
from app.db.models import USER_ROLES, UserRow
from app.schemas import UserRole

# Not a real credential: the model stores whatever hash text it is given.
PLACEHOLDER_HASH = "hash-placeholder"


@pytest.fixture
def session(session_factory: sessionmaker[Session]) -> Session:
    with session_factory() as open_session:
        yield open_session


def make_user(**overrides: object) -> UserRow:
    values = {"username": "alice", "hashed_password": PLACEHOLDER_HASH, "role": "viewer"}
    values.update(overrides)
    return UserRow(**values)


def test_username_must_be_unique(session: Session) -> None:
    session.add(make_user(username="alice", role="viewer"))
    session.flush()

    session.add(make_user(username="alice", role="admin"))
    with pytest.raises(IntegrityError):
        session.flush()


def test_usernames_that_differ_only_by_case_cannot_exist(session: Session) -> None:
    # Stored names are lower case, so "Alice" could never collide with "alice" and would
    # become a second account that looks identical on screen.
    session.add(make_user(username="Alice"))
    with pytest.raises(IntegrityError):
        session.flush()


def test_username_is_covered_by_a_unique_index(engine: Engine) -> None:
    indexes = {index["name"]: index for index in inspect(engine).get_indexes("users")}

    assert indexes["ix_users_username"]["column_names"] == ["username"]
    assert indexes["ix_users_username"]["unique"]


@pytest.mark.parametrize("role", ["admin", "viewer"])
def test_the_two_known_roles_are_stored(session: Session, role: str) -> None:
    session.add(make_user(role=role))
    session.flush()

    assert session.query(UserRow).one().role == role


@pytest.mark.parametrize("role", ["superuser", "Admin", "ADMIN", ""])
def test_the_database_rejects_any_other_role(session: Session, role: str) -> None:
    session.add(make_user(role=role))
    with pytest.raises(IntegrityError):
        session.flush()


def test_schema_and_database_agree_on_the_roles() -> None:
    assert set(get_args(UserRole)) == set(USER_ROLES)


def test_new_user_is_active_by_default_and_created_in_utc(
    session: Session, engine: Engine
) -> None:
    before = datetime.now(UTC)
    session.add(make_user())
    session.commit()
    after = datetime.now(UTC)

    assert session.query(UserRow).one().is_active is True
    with engine.connect() as connection:
        (stored,) = connection.exec_driver_sql("SELECT created_at FROM users").one()
    # SQLite keeps the wall-clock text only; reading it as UTC must land inside the
    # window, which a local-time timestamp would miss on any machine outside UTC.
    created = datetime.fromisoformat(stored).replace(tzinfo=UTC)
    assert before.replace(microsecond=0) <= created <= after


def test_a_deleted_users_id_is_never_reused(session: Session) -> None:
    first = make_user(username="first")
    session.add(first)
    session.flush()
    first_id = first.id
    session.delete(first)
    session.flush()

    second = make_user(username="second")
    session.add(second)
    session.flush()

    assert second.id > first_id


def test_init_db_adds_users_to_an_existing_database_and_keeps_its_data(tmp_path) -> None:
    # The tables as they were before Hands-on 9, with a row in each.
    engine = create_engine(f"sqlite:///{tmp_path / 'before_users.db'}")
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE devices (device_id VARCHAR NOT NULL, name VARCHAR NOT NULL, "
            "device_type VARCHAR NOT NULL, ip_address VARCHAR NOT NULL, "
            "status VARCHAR NOT NULL, PRIMARY KEY (device_id))"
        )
        connection.exec_driver_sql(
            "CREATE TABLE alerts (id INTEGER NOT NULL, device_id VARCHAR NOT NULL, "
            "message VARCHAR NOT NULL, timestamp DATETIME NOT NULL, PRIMARY KEY (id))"
        )
        connection.exec_driver_sql(
            "INSERT INTO devices VALUES ('RTR-1', 'Kept router', 'router', '10.0.0.1', 'online')"
        )
        connection.exec_driver_sql(
            "INSERT INTO alerts (device_id, message, timestamp) "
            "VALUES ('RTR-1', 'kept alert', '2026-12-01 12:00:00.000000')"
        )
    assert "users" not in inspect(engine).get_table_names()

    init_db(engine)
    init_db(engine)  # safe to repeat

    assert "users" in inspect(engine).get_table_names()
    with engine.connect() as connection:
        devices = connection.exec_driver_sql("SELECT device_id, name FROM devices").all()
        alerts = connection.exec_driver_sql("SELECT message FROM alerts").all()
        users = connection.exec_driver_sql("SELECT COUNT(*) FROM users").scalar_one()
    assert devices == [("RTR-1", "Kept router")]
    assert alerts == [("kept alert",)]
    assert users == 0
    engine.dispose()
