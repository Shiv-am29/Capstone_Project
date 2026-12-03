from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.database import get_session, init_db, session_dependency
from app.main import create_app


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
def client(app: FastAPI) -> TestClient:
    # Not used as a context manager, so the startup hook never touches netpulse.db.
    return TestClient(app)
