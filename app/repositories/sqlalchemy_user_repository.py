from datetime import timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import UserRow
from app.repositories.contracts import DuplicateUserError, UserAccount
from app.schemas import UserRole


def _to_account(row: UserRow) -> UserAccount:
    # SQLite does not keep tzinfo; users are always stored as UTC.
    created_at = row.created_at
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    return UserAccount(
        id=row.id,
        username=row.username,
        hashed_password=row.hashed_password,
        role=row.role,
        is_active=row.is_active,
        created_at=created_at,
    )


class SQLAlchemyUserRepository:
    """Stages writes on the session; the get_session() dependency commits."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_username(self, username: str) -> UserAccount | None:
        statement = select(UserRow).where(UserRow.username == username)
        row = self._session.scalars(statement).first()
        return _to_account(row) if row is not None else None

    def get_by_id(self, user_id: int) -> UserAccount | None:
        row = self._session.get(UserRow, user_id)
        return _to_account(row) if row is not None else None

    def add_user(
        self, username: str, hashed_password: str, role: UserRole
    ) -> UserAccount:
        if username != username.lower():
            # Fail loudly instead of letting the CHECK constraint look like a duplicate.
            raise ValueError("A username must be lower case.")
        row = UserRow(username=username, hashed_password=hashed_password, role=role)
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as exc:
            # With a valid role and a lower-case name, the unique username is the only
            # constraint left to violate.
            raise DuplicateUserError(username) from exc
        return _to_account(row)

    def set_password_hash(self, username: str, hashed_password: str) -> bool:
        statement = select(UserRow).where(UserRow.username == username)
        row = self._session.scalars(statement).first()
        if row is None:
            return False
        row.hashed_password = hashed_password
        self._session.flush()
        return True
