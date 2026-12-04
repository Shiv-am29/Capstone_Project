from collections.abc import Callable, Iterator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

DATABASE_URL = "sqlite:///./netpulse.db"


class Base(DeclarativeBase):
    pass


# check_same_thread=False: FastAPI runs sync routes and dependencies in a thread pool.
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def session_dependency(
    factory: Callable[[], Session],
) -> Callable[[], Iterator[Session]]:
    """Build a unit-of-work dependency: one commit on success, rollback on error."""

    def dependency() -> Iterator[Session]:
        session = factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    return dependency


get_session = session_dependency(lambda: SessionLocal())


def init_db(bind: Engine = engine) -> None:
    from app.db import models  # noqa: F401  (register tables on Base.metadata)

    Base.metadata.create_all(bind=bind)
    # create_all skips tables that already exist, so add indexes introduced later to
    # an existing database. No rows are read or changed.
    for table in Base.metadata.sorted_tables:
        for index in table.indexes:
            index.create(bind=bind, checkfirst=True)
