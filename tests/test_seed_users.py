from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.database import init_db
from app.db.models import AlertRow, DeviceRow, UserRow
from app.repositories.sqlalchemy_user_repository import SQLAlchemyUserRepository
from app.security import hash_password, verify_password
import scripts.seed_users as seed_module
from scripts.seed_users import (
    DEMO_USERS,
    SeedError,
    read_demo_passwords,
    run,
    seed_users,
)

# Test-only values; the real demo passwords live in the git-ignored .env.
ADMIN_PASSWORD = "AdminSeedPassword-1"
VIEWER_PASSWORD = "ViewerSeedPassword-2"
PASSWORDS = {"admin": ADMIN_PASSWORD, "viewer": VIEWER_PASSWORD}
ENVIRON = {"DEMO_ADMIN_PASSWORD": ADMIN_PASSWORD, "DEMO_VIEWER_PASSWORD": VIEWER_PASSWORD}


def seed(session_factory: sessionmaker[Session], **options: bool):
    with session_factory() as session:
        result = seed_users(SQLAlchemyUserRepository(session), PASSWORDS, **options)
        session.commit()
    return result


def stored_users(session_factory: sessionmaker[Session]) -> dict[str, UserRow]:
    with session_factory() as session:
        return {row.username: row for row in session.scalars(select(UserRow))}


def test_the_demo_accounts_are_one_admin_and_one_viewer() -> None:
    assert [(user.username, user.role) for user in DEMO_USERS] == [
        ("admin", "admin"),
        ("viewer", "viewer"),
    ]


def test_first_run_inserts_both_users_with_argon2_hashes(
    session_factory: sessionmaker[Session],
) -> None:
    result = seed(session_factory)

    assert [(a.user.username, a.action) for a in result.actions] == [
        ("admin", "inserted"),
        ("viewer", "inserted"),
    ]
    users = stored_users(session_factory)
    assert {name: (row.role, row.is_active) for name, row in users.items()} == {
        "admin": ("admin", True),
        "viewer": ("viewer", True),
    }
    for name, row in users.items():
        assert row.hashed_password.startswith("$argon2id$")
        assert PASSWORDS[name] not in row.hashed_password
        assert verify_password(PASSWORDS[name], row.hashed_password)


def test_second_run_skips_both_users_and_changes_nothing(
    session_factory: sessionmaker[Session],
) -> None:
    seed(session_factory)
    before = {n: (r.id, r.hashed_password, r.created_at) for n, r in stored_users(session_factory).items()}

    result = seed(session_factory)

    assert [a.action for a in result.actions] == ["skipped", "skipped"]
    assert result.count("inserted") == 0
    after = {n: (r.id, r.hashed_password, r.created_at) for n, r in stored_users(session_factory).items()}
    assert after == before  # same rows, same hashes: nothing was overwritten
    assert len(after) == 2


def test_an_existing_user_is_never_overwritten(session_factory: sessionmaker[Session]) -> None:
    with session_factory() as session:
        session.add(
            UserRow(
                username="admin",
                hashed_password=hash_password("SomeoneElsesPassword-3"),
                role="viewer",  # deliberately not what the demo would create
                is_active=False,
            )
        )
        session.commit()

    result = seed(session_factory)

    assert [a.action for a in result.actions] == ["skipped", "inserted"]
    admin = stored_users(session_factory)["admin"]
    assert (admin.role, admin.is_active) == ("viewer", False)
    assert verify_password("SomeoneElsesPassword-3", admin.hashed_password)
    assert not verify_password(ADMIN_PASSWORD, admin.hashed_password)
    assert "viewer" in result.actions[0].detail and "inactive" in result.actions[0].detail


def test_reset_passwords_replaces_only_the_hash(session_factory: sessionmaker[Session]) -> None:
    seed(session_factory)
    with session_factory() as session:  # an operator has changed things since
        admin = session.scalars(select(UserRow).where(UserRow.username == "admin")).one()
        admin.is_active = False
        session.commit()
    original_id = stored_users(session_factory)["admin"].id
    changed = {"admin": "ChangedAdminPassword-4", "viewer": VIEWER_PASSWORD}

    with session_factory() as session:
        result = seed_users(SQLAlchemyUserRepository(session), changed, reset_passwords=True)
        session.commit()

    assert [a.action for a in result.actions] == ["reset", "reset"]
    users = stored_users(session_factory)
    assert set(users) == {"admin", "viewer"}  # a reset never adds or removes accounts
    admin = users["admin"]
    assert verify_password("ChangedAdminPassword-4", admin.hashed_password)
    assert not verify_password(ADMIN_PASSWORD, admin.hashed_password)
    assert (admin.id, admin.role, admin.is_active) == (original_id, "admin", False)


def test_reset_passwords_still_inserts_a_missing_user(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory() as session:
        SQLAlchemyUserRepository(session).add_user("viewer", hash_password(VIEWER_PASSWORD), "viewer")
        session.commit()

    result = seed(session_factory, reset_passwords=True)

    assert [(a.user.username, a.action) for a in result.actions] == [
        ("admin", "inserted"),
        ("viewer", "reset"),
    ]


# --- reading the passwords --------------------------------------------------------------


def test_passwords_come_from_the_environment(tmp_path: Path) -> None:
    assert read_demo_passwords(tmp_path / ".env", ENVIRON) == PASSWORDS


def test_passwords_come_from_the_env_file_and_the_environment_wins(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        f"DEMO_ADMIN_PASSWORD=FileAdminPassword-9\nDEMO_VIEWER_PASSWORD={VIEWER_PASSWORD}\n"
    )

    passwords = read_demo_passwords(env_file, {"DEMO_ADMIN_PASSWORD": ADMIN_PASSWORD})

    assert passwords == {"admin": ADMIN_PASSWORD, "viewer": VIEWER_PASSWORD}


@pytest.mark.parametrize("value", [None, "", "   ", "<choose-a-password-of-at-least-12-characters>"])
def test_a_missing_or_placeholder_password_is_an_error_that_names_the_variable(
    tmp_path: Path, value: str | None
) -> None:
    environ = {**ENVIRON}
    if value is None:
        del environ["DEMO_VIEWER_PASSWORD"]
    else:
        environ["DEMO_VIEWER_PASSWORD"] = value

    with pytest.raises(SeedError, match="DEMO_VIEWER_PASSWORD is not set") as caught:
        read_demo_passwords(tmp_path / ".env", environ)

    assert ADMIN_PASSWORD not in str(caught.value)


@pytest.mark.parametrize("length", [1, 11, 129])
def test_a_password_outside_the_length_policy_is_refused_without_echoing_it(
    tmp_path: Path, length: int
) -> None:
    bad = "x" * length

    with pytest.raises(SeedError, match="12-128 characters") as caught:
        read_demo_passwords(tmp_path / ".env", {**ENVIRON, "DEMO_ADMIN_PASSWORD": bad})

    assert bad not in str(caught.value)


def test_the_two_accounts_may_not_share_a_password(tmp_path: Path) -> None:
    same = {"DEMO_ADMIN_PASSWORD": ADMIN_PASSWORD, "DEMO_VIEWER_PASSWORD": ADMIN_PASSWORD}

    with pytest.raises(SeedError, match="must not share a password") as caught:
        read_demo_passwords(tmp_path / ".env", same)

    assert ADMIN_PASSWORD not in str(caught.value)


# --- the whole script on a database file -------------------------------------------------


def test_run_adds_users_to_an_existing_database_and_keeps_devices_and_alerts(
    tmp_path: Path,
) -> None:
    database = tmp_path / "netpulse.db"
    engine = create_engine(f"sqlite:///{database}")
    init_db(engine)
    with Session(engine) as session:
        session.add(DeviceRow(device_id="RTR-1", name="Kept", device_type="router", ip_address="10.0.0.1", status="online"))
        session.commit()
    engine.dispose()

    run(database, env_file=tmp_path / ".env", environ=ENVIRON)
    run(database, env_file=tmp_path / ".env", environ=ENVIRON)  # twice, as the lab asks

    engine = create_engine(f"sqlite:///{database}")
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(UserRow)) == 2
        assert session.scalar(select(func.count()).select_from(DeviceRow)) == 1
        assert session.scalar(select(func.count()).select_from(AlertRow)) == 0
    engine.dispose()


def test_a_bad_configuration_stops_before_the_database_is_created(tmp_path: Path) -> None:
    database = tmp_path / "must-not-exist.db"

    with pytest.raises(SeedError):
        run(database, env_file=tmp_path / ".env", environ={})

    assert not database.exists()


def test_the_report_never_contains_a_password_or_a_hash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for name, value in ENVIRON.items():
        monkeypatch.setenv(name, value)
    database = tmp_path / "netpulse.db"

    assert seed_module.main(["--database", str(database)]) == 0
    assert seed_module.main(["--database", str(database)]) == 0
    printed = capsys.readouterr()

    engine = create_engine(f"sqlite:///{database}")
    with Session(engine) as session:
        hashes = [row.hashed_password for row in session.scalars(select(UserRow))]
    engine.dispose()
    everything = printed.out + printed.err
    for secret in (ADMIN_PASSWORD, VIEWER_PASSWORD, *hashes, "argon2"):
        assert secret not in everything
    lines = printed.out.splitlines()
    assert any("inserted" in line and "admin" in line for line in lines)
    assert any("skipped" in line and "viewer" in line for line in lines)
    assert lines[-1] == "Done: 0 inserted, 2 skipped, 0 passwords reset."


def test_main_reports_a_configuration_problem_and_exits_with_an_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise SeedError("DEMO_ADMIN_PASSWORD is not set.")

    monkeypatch.setattr(seed_module, "run", refuse)

    assert seed_module.main(["--database", str(tmp_path / "x.db")]) == 2
    assert "Cannot seed users: DEMO_ADMIN_PASSWORD is not set." in capsys.readouterr().err


# --- the seeded accounts behave as the lab describes -------------------------------------


def test_seeded_accounts_sign_in_and_respect_their_roles(
    anonymous_client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    seed(session_factory)

    def sign_in(username: str) -> dict[str, str]:
        response = anonymous_client.post(
            "/auth/login", json={"username": username, "password": PASSWORDS[username]}
        )
        assert response.status_code == 200
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    admin, viewer = sign_in("admin"), sign_in("viewer")

    profile = anonymous_client.get("/auth/me", headers=admin).json()
    assert (profile["username"], profile["role"], profile["is_active"]) == ("admin", "admin", True)
    assert anonymous_client.get("/auth/me", headers=viewer).json()["role"] == "viewer"
    assert "hash" not in anonymous_client.get("/auth/me", headers=admin).text

    device = {"device_id": "RTR-9", "name": "Seed Router", "device_type": "router", "ip_address": "10.9.0.1"}
    assert anonymous_client.get("/devices").status_code == 401  # no token
    assert anonymous_client.get("/devices", headers={"Authorization": "Bearer invalid"}).status_code == 401
    assert anonymous_client.get("/devices", headers=viewer).status_code == 200  # viewers read
    assert anonymous_client.post("/devices", json=device, headers=viewer).status_code == 403
    assert anonymous_client.post("/devices", json=device, headers=admin).status_code == 201
    assert (
        anonymous_client.patch("/devices/RTR-9/status", json={"status": "offline"}, headers=viewer).status_code
        == 403
    )
    updated = anonymous_client.patch("/devices/RTR-9/status", json={"status": "offline"}, headers=admin)
    assert updated.status_code == 200 and updated.json()["status"] == "offline"
    assert len(anonymous_client.get("/alerts", headers=viewer).json()) == 1
