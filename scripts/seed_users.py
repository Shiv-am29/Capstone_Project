"""Create the demo admin and viewer accounts in the NetPulse SQLite database.

Run from the project root:  python -m scripts.seed_users

The passwords are never in the code or on the command line. Set them in the git-ignored
.env file (copy .env.example to .env first; never paste them into chat or a commit):

    DEMO_ADMIN_PASSWORD=...    12-128 characters
    DEMO_VIEWER_PASSWORD=...   12-128 characters, different from the admin's

Safe to repeat: a user that already exists is skipped and left exactly as it is, so a
second run changes nothing. To replace the password of an existing demo user with the
value now in .env, add --reset-passwords; roles and active flags are still never changed.
The report lists usernames, roles and what happened, never a password or a hash.
"""

import argparse
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    # Lets `python scripts/seed_users.py` import the app package.
    sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.engine import URL  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.config import (  # noqa: E402
    ENV_FILE,
    MAX_PASSWORD_LENGTH,
    MIN_PASSWORD_LENGTH,
    read_setting,
)
from app.db.database import init_db  # noqa: E402
from app.repositories.contracts import (  # noqa: E402
    DuplicateUserError,
    UserAccount,
    UserRepository,
)
from app.repositories.sqlalchemy_user_repository import (  # noqa: E402
    SQLAlchemyUserRepository,
)
from app.schemas import UserRole  # noqa: E402
from app.security import (  # noqa: E402
    PasswordPolicyError,
    hash_password,
    validate_new_password,
)

DEFAULT_DATABASE = PROJECT_ROOT / "netpulse.db"


@dataclass(frozen=True)
class DemoUser:
    username: str
    role: UserRole
    password_variable: str


DEMO_USERS = (
    DemoUser("admin", "admin", "DEMO_ADMIN_PASSWORD"),
    DemoUser("viewer", "viewer", "DEMO_VIEWER_PASSWORD"),
)


class SeedError(Exception):
    """The seed cannot run. The message never contains a password."""


@dataclass(frozen=True)
class SeedAction:
    user: DemoUser
    action: str  # "inserted", "skipped" or "reset"
    detail: str = ""


@dataclass(frozen=True)
class SeedResult:
    actions: tuple[SeedAction, ...]

    def count(self, action: str) -> int:
        return sum(1 for item in self.actions if item.action == action)


def read_demo_passwords(
    env_file: Path = ENV_FILE, environ: Mapping[str, str] | None = None
) -> dict[str, str]:
    """The demo passwords by username, checked before anything is written.

    Errors name the variable that is wrong, never its value.
    """
    passwords: dict[str, str] = {}
    for demo in DEMO_USERS:
        password = read_setting(demo.password_variable, env_file, environ)
        if password is None:
            raise SeedError(
                f"{demo.password_variable} is not set. Copy .env.example to .env and "
                "choose the password there (not in chat, a commit or a screenshot)."
            )
        try:
            validate_new_password(password)
        except PasswordPolicyError:
            raise SeedError(
                f"{demo.password_variable} must be {MIN_PASSWORD_LENGTH}-"
                f"{MAX_PASSWORD_LENGTH} characters long."
            ) from None
        passwords[demo.username] = password
    if len(set(passwords.values())) != len(passwords):
        raise SeedError("The demo accounts must not share a password: choose different ones.")
    return passwords


def _describe(account: UserAccount) -> str:
    state = "active" if account.is_active else "inactive"
    return f"already exists as {account.role}, {state}"


def seed_users(
    users: UserRepository,
    passwords: Mapping[str, str],
    *,
    reset_passwords: bool = False,
) -> SeedResult:
    """Create the demo users that are missing. The caller owns the transaction.

    An existing user is never modified, except that --reset-passwords replaces the
    password hash (and nothing else).
    """
    actions: list[SeedAction] = []
    for demo in DEMO_USERS:
        existing = users.get_by_username(demo.username)
        if existing is None:
            users.add_user(demo.username, hash_password(passwords[demo.username]), demo.role)
            actions.append(SeedAction(demo, "inserted"))
        elif reset_passwords:
            users.set_password_hash(demo.username, hash_password(passwords[demo.username]))
            actions.append(SeedAction(demo, "reset", _describe(existing)))
        else:
            actions.append(SeedAction(demo, "skipped", _describe(existing)))
    return SeedResult(tuple(actions))


def run(
    database: Path,
    *,
    reset_passwords: bool = False,
    env_file: Path = ENV_FILE,
    environ: Mapping[str, str] | None = None,
) -> SeedResult:
    passwords = read_demo_passwords(env_file, environ)  # before the database is touched
    engine = create_engine(URL.create("sqlite", database=str(database.resolve())))
    try:
        init_db(engine)  # creates missing tables only; existing data is untouched
        with Session(engine) as session:
            result = seed_users(
                SQLAlchemyUserRepository(session), passwords, reset_passwords=reset_passwords
            )
            session.commit()
        return result
    except DuplicateUserError:
        raise SeedError("A demo user was created by someone else meanwhile; run it again.") from None
    finally:
        engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Create the demo admin and viewer accounts (passwords come from .env)."
    )
    parser.add_argument(
        "--database",
        type=Path,
        default=DEFAULT_DATABASE,
        help="SQLite file to seed (default: the project's netpulse.db)",
    )
    parser.add_argument(
        "--reset-passwords",
        action="store_true",
        help="replace the password of demo users that already exist with the value in .env",
    )
    args = parser.parse_args(argv)

    try:
        result = run(args.database, reset_passwords=args.reset_passwords)
    except SeedError as error:
        print(f"Cannot seed users: {error}", file=sys.stderr)
        return 2

    print(f"Database: {args.database.resolve()}")
    for item in result.actions:
        detail = {
            "inserted": f"(role {item.user.role})",
            "skipped": f"({item.detail}; left unchanged)",
            "reset": f"({item.detail}; password replaced, role and status unchanged)",
        }[item.action]
        print(f"  {item.action:<9} {item.user.username:<8} {detail}")
    print(
        f"Done: {result.count('inserted')} inserted, {result.count('skipped')} skipped, "
        f"{result.count('reset')} passwords reset."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
