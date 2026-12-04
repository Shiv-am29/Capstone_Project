import os
import secrets

# The app reads its security settings once, on first use. Fix them here, before any test
# imports the app: tests then never read or write the real .env, and every app instance
# created during the run signs and verifies tokens with the same key.
os.environ["JWT_SECRET_KEY"] = secrets.token_urlsafe(48)
os.environ["JWT_EXPIRE_MINUTES"] = "30"
os.environ["CORS_ORIGINS"] = "http://localhost:5173,http://127.0.0.1:5173"

from collections.abc import Callable, Iterator  # noqa: E402
from datetime import datetime  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import Engine, create_engine  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402

from app.config import get_security_settings  # noqa: E402
from app.db.database import get_session, init_db, session_dependency  # noqa: E402
from app.db.models import UserRow  # noqa: E402
from app.main import create_app  # noqa: E402
from app.security import create_access_token, hash_password  # noqa: E402

# One Argon2 hash shared by every test user: hashing is deliberately slow.
TEST_PASSWORD = "correct-horse-battery-staple"
TEST_PASSWORD_HASH = hash_password(TEST_PASSWORD)


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    """A fresh temporary SQLite file per test; never the live netpulse.db."""
    test_engine = create_engine(
        f"sqlite:///{tmp_path / 'test_netpulse.db'}",
        connect_args={"check_same_thread": False},
    )
    init_db(test_engine)
    yield test_engine
    test_engine.dispose()


@pytest.fixture
def session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture
def app(session_factory: sessionmaker[Session]) -> FastAPI:
    application = create_app()
    application.dependency_overrides[get_session] = session_dependency(session_factory)
    return application


@pytest.fixture
def make_user(session_factory: sessionmaker[Session]) -> Callable[..., int]:
    """Create a user in the test database and return its id."""

    def create(
        username: str,
        role: str,
        *,
        is_active: bool = True,
        password_hash: str = TEST_PASSWORD_HASH,
    ) -> int:
        with session_factory() as session:
            row = UserRow(
                username=username,
                hashed_password=password_hash,
                role=role,
                is_active=is_active,
            )
            session.add(row)
            session.commit()
            return row.id

    return create


def bearer(user_id: int, *, now: datetime | None = None) -> dict[str, str]:
    """An Authorization header with a genuine token for `user_id`."""
    token = create_access_token(user_id, get_security_settings(), now=now)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def demo_password() -> str:
    """The password every test user was created with."""
    return TEST_PASSWORD


@pytest.fixture
def demo_password_hash() -> str:
    return TEST_PASSWORD_HASH


@pytest.fixture
def headers_for() -> Callable[..., dict[str, str]]:
    """headers_for(user_id, now=...) gives an Authorization header with a real token."""
    return bearer


@pytest.fixture
def admin_headers(make_user: Callable[..., int]) -> dict[str, str]:
    return bearer(make_user("admin", "admin"))


@pytest.fixture
def viewer_headers(make_user: Callable[..., int]) -> dict[str, str]:
    return bearer(make_user("viewer", "viewer"))


@pytest.fixture
def client(app: FastAPI, admin_headers: dict[str, str]) -> TestClient:
    """Signed in as an admin, so the pre-authentication tests keep their assertions."""
    # Not used as a context manager, so the startup hook never touches netpulse.db.
    return TestClient(app, headers=admin_headers)


@pytest.fixture
def viewer_client(app: FastAPI, viewer_headers: dict[str, str]) -> TestClient:
    return TestClient(app, headers=viewer_headers)


@pytest.fixture
def anonymous_client(app: FastAPI) -> TestClient:
    return TestClient(app)
