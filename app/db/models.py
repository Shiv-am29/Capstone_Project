from datetime import UTC, datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Index, Integer, String, true
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base

# The roles NetPulse understands. app.schemas.UserRole must list the same values
# (tests/test_user_model.py fails if the two drift apart).
USER_ROLES = ("admin", "viewer")


class DeviceRow(Base):
    __tablename__ = "devices"

    device_id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    device_type: Mapped[str] = mapped_column(String)
    ip_address: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String)


class AlertRow(Base):
    __tablename__ = "alerts"
    # The analytics queries join, group and look up alerts by device. EXPLAIN QUERY PLAN
    # (see README, "Query plans") shows they scan the whole table without this index.
    __table_args__ = (Index("ix_alerts_device_id_timestamp", "device_id", "timestamp"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    device_id: Mapped[str] = mapped_column(String)
    message: Mapped[str] = mapped_column(String)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class UserRow(Base):
    """A person who may sign in. Only the Argon2 hash of the password is stored."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "role IN (" + ", ".join(f"'{role}'" for role in USER_ROLES) + ")",
            name="ck_users_role",
        ),
        # SQLite compares text case-sensitively, so without this "Admin" and "admin"
        # would be two accounts that look the same on screen.
        CheckConstraint("username = lower(username)", name="ck_users_username_lowercase"),
        # AUTOINCREMENT stops SQLite from reusing the id of a deleted user, so a token
        # issued for the old user can never open a newer account.
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # unique=True with index=True creates one unique index (ix_users_username).
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # Stored as UTC. SQLite does not keep tzinfo, so readers attach UTC again.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
