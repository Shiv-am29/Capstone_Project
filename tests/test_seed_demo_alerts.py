import sqlite3
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import AlertRow, DeviceRow
from scripts.seed_demo_alerts import DEMO_ALERTS, DEMO_MARKER, main, run

NOW = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)
REAL_ALERT = "Device RTR-101 changed from online to offline."

# device_id -> (name, device_type, ip_address)
DEVICES = {
    "RTR-101": ("Branch Router", "router", "192.168.10.1"),
    "RTR-602": ("Branch-Router-02", "router", "192.168.60.12"),
    "SW-603": ("Branch-Switch-03", "switch", "10.20.60.23"),
    "SRV-603": ("Backup-Server-03", "server", "172.16.60.33"),
}


def populate(
    session_factory: sessionmaker[Session], *, without: tuple[str, ...] = ()
) -> None:
    """Offline devices like the live database, plus one real alert on RTR-101."""
    with session_factory() as session:
        for device_id, (name, device_type, ip_address) in DEVICES.items():
            if device_id not in without:
                session.add(
                    DeviceRow(
                        device_id=device_id,
                        name=name,
                        device_type=device_type,
                        ip_address=ip_address,
                        status="offline",
                    )
                )
        session.add(
            AlertRow(
                device_id="RTR-101",
                message=REAL_ALERT,
                timestamp=datetime(2026, 4, 30, 8, 0),
            )
        )
        session.commit()


def state(session_factory: sessionmaker[Session]) -> tuple[list, list]:
    with session_factory() as session:
        devices = session.execute(
            select(
                DeviceRow.device_id,
                DeviceRow.name,
                DeviceRow.device_type,
                DeviceRow.ip_address,
                DeviceRow.status,
            ).order_by(DeviceRow.device_id)
        ).all()
        alerts = session.execute(
            select(
                AlertRow.id, AlertRow.device_id, AlertRow.message, AlertRow.timestamp
            ).order_by(AlertRow.id)
        ).all()
    return devices, alerts


def database_file(engine: Engine) -> Path:
    return Path(str(engine.url.database))


def backup_files(backup_dir: Path) -> list[Path]:
    return sorted(backup_dir.glob("*.db")) if backup_dir.exists() else []


def count_in(database: Path, table: str) -> int:
    connection = sqlite3.connect(database)
    try:
        return connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        connection.close()


def test_demo_alerts_are_marked_unique_and_include_a_repeated_device() -> None:
    assert all(alert.message.startswith(DEMO_MARKER) for alert in DEMO_ALERTS)
    # The (device_id, message) pair is the idempotency key, so it must be unique.
    assert len({(a.device_id, a.message) for a in DEMO_ALERTS}) == len(DEMO_ALERTS)
    assert max(Counter(a.device_id for a in DEMO_ALERTS).values()) >= 2
    minutes = [alert.minutes_ago for alert in DEMO_ALERTS]
    assert minutes == sorted(minutes, reverse=True)  # oldest first


def test_seed_adds_marked_alerts_with_rising_ids_and_timestamps(
    engine: Engine, session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    populate(session_factory)

    run(database_file(engine), backup_dir=tmp_path / "backups", now=NOW)

    _, alerts = state(session_factory)
    demo = [alert for alert in alerts if alert.message.startswith(DEMO_MARKER)]
    assert [(a.device_id, a.message) for a in demo] == [
        (a.device_id, a.message) for a in DEMO_ALERTS
    ]
    assert [a.timestamp for a in demo] == [
        NOW.replace(tzinfo=None) - timedelta(minutes=a.minutes_ago)
        for a in DEMO_ALERTS
    ]
    assert [a.id for a in demo] == sorted(a.id for a in demo)


def test_seed_is_repeatable_and_a_second_run_changes_nothing(
    engine: Engine,
    session_factory: sessionmaker[Session],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    populate(session_factory)
    backups = tmp_path / "backups"

    run(database_file(engine), backup_dir=backups, now=NOW)
    after_first = state(session_factory)
    capsys.readouterr()
    run(database_file(engine), backup_dir=backups, now=NOW + timedelta(hours=1))

    assert state(session_factory) == after_first
    assert len(backup_files(backups)) == 1  # nothing to write, so no new backup
    output = capsys.readouterr().out
    assert output.count("already present as alert #") == len(DEMO_ALERTS)
    assert "Nothing to add" in output


def test_seed_never_touches_device_rows_or_existing_alerts(
    engine: Engine, session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    populate(session_factory)
    devices_before, alerts_before = state(session_factory)

    run(database_file(engine), backup_dir=tmp_path / "backups", now=NOW)

    devices_after, alerts_after = state(session_factory)
    assert devices_after == devices_before
    assert alerts_after[: len(alerts_before)] == alerts_before
    assert len(alerts_after) == len(alerts_before) + len(DEMO_ALERTS)


def test_seed_skips_alerts_for_devices_that_are_not_registered(
    engine: Engine,
    session_factory: sessionmaker[Session],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    populate(session_factory, without=("SRV-603",))

    run(database_file(engine), backup_dir=tmp_path / "backups", now=NOW)

    devices, alerts = state(session_factory)
    assert "SRV-603" not in {device.device_id for device in devices}
    assert "SRV-603" not in {alert.device_id for alert in alerts}
    assert len(alerts) == 1 + len(DEMO_ALERTS) - 1
    assert "(device is not registered)" in capsys.readouterr().out


def test_cleanup_removes_only_the_demo_alerts_and_is_reversible(
    engine: Engine,
    session_factory: sessionmaker[Session],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    populate(session_factory)
    with session_factory() as session:
        # Neither of these is a demo alert, though both look a bit like one.
        session.add_all(
            [
                AlertRow(
                    device_id="RTR-602",
                    message=f"{DEMO_MARKER} an operator's own note",
                    timestamp=datetime(2026, 4, 29, 9, 0),
                ),
                AlertRow(
                    device_id="RTR-602",
                    message="Device RTR-602 changed from online to offline.",
                    timestamp=datetime(2026, 4, 29, 8, 0),
                ),
            ]
        )
        session.commit()
    before = state(session_factory)
    database, backups = database_file(engine), tmp_path / "backups"

    run(database, backup_dir=backups, now=NOW)
    run(database, cleanup=True, backup_dir=backups, now=NOW)

    assert state(session_factory) == before
    capsys.readouterr()
    run(database, cleanup=True, backup_dir=backups, now=NOW)
    assert "Nothing to remove" in capsys.readouterr().out
    assert state(session_factory) == before

    run(database, backup_dir=backups, now=NOW)  # seeding again works after cleanup
    _, alerts = state(session_factory)
    assert sum(a.message.startswith(DEMO_MARKER) for a in alerts) == len(DEMO_ALERTS) + 1


def test_backup_is_taken_before_the_write_and_never_overwritten(
    engine: Engine, session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    populate(session_factory)
    database, backups = database_file(engine), tmp_path / "backups"

    run(database, backup_dir=backups, now=NOW)
    run(database, cleanup=True, backup_dir=backups, now=NOW)  # same second

    seed_backup = backups / f"{database.stem}-20260501-120000.db"
    cleanup_backup = backups / f"{database.stem}-20260501-120000-1.db"
    assert set(backup_files(backups)) == {seed_backup, cleanup_backup}
    assert count_in(seed_backup, "alerts") == 1  # the state before seeding
    assert count_in(seed_backup, "devices") == len(DEVICES)
    assert count_in(cleanup_backup, "alerts") == 1 + len(DEMO_ALERTS)  # before cleanup
    assert count_in(database, "alerts") == 1


def test_dry_run_writes_nothing_and_makes_no_backup(
    engine: Engine,
    session_factory: sessionmaker[Session],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    populate(session_factory)
    before = state(session_factory)
    database, backups = database_file(engine), tmp_path / "backups"

    run(database, dry_run=True, backup_dir=backups, now=NOW)
    assert state(session_factory) == before
    assert "would insert" in capsys.readouterr().out

    run(database, backup_dir=backups, now=NOW)
    seeded = state(session_factory)
    run(database, cleanup=True, dry_run=True, backup_dir=backups, now=NOW)
    assert state(session_factory) == seeded
    assert "would remove" in capsys.readouterr().out
    assert len(backup_files(backups)) == 1  # only the real seed run made one


def test_cli_reports_the_backup_and_alert_ids(
    engine: Engine,
    session_factory: sessionmaker[Session],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    populate(session_factory)
    backups = tmp_path / "backups"

    main(["--database", str(database_file(engine)), "--backup-dir", str(backups)])

    output = capsys.readouterr().out
    assert f"Backup:   {backups.resolve()}" in output
    assert "integrity_check: ok" in output
    assert "inserted      #2" in output  # the real alert is #1
    assert "Before:   4 devices, 1 alerts (0 demo, 1 other)" in output
    assert "After:    4 devices, 5 alerts (4 demo, 1 other)" in output


def test_refuses_to_create_a_database_or_missing_tables(tmp_path: Path) -> None:
    missing = tmp_path / "missing.db"
    with pytest.raises(SystemExit, match="no database file"):
        main(["--database", str(missing), "--backup-dir", str(tmp_path / "backups")])
    assert not missing.exists()

    empty = tmp_path / "empty.db"
    sqlite3.connect(empty).close()
    with pytest.raises(SystemExit, match="does not create tables"):
        main(["--database", str(empty), "--backup-dir", str(tmp_path / "backups")])
    connection = sqlite3.connect(empty)
    try:
        assert connection.execute("SELECT name FROM sqlite_master").fetchall() == []
    finally:
        connection.close()
    assert backup_files(tmp_path / "backups") == []


def test_analytics_endpoint_reflects_the_seeded_alerts(
    engine: Engine,
    session_factory: sessionmaker[Session],
    client: TestClient,
    tmp_path: Path,
) -> None:
    populate(session_factory)
    assert client.get("/analytics/devices").json()["alerts"]["repeated_devices"] == []

    run(database_file(engine), backup_dir=tmp_path / "backups", now=NOW)

    alerts = client.get("/analytics/devices").json()["alerts"]
    assert alerts["total"] == 5
    assert alerts["repeated_devices"] == [
        {"device_id": "RTR-602", "device_name": "Branch-Router-02", "alert_count": 2}
    ]
    assert {(d["device_id"], d["alert_count"]) for d in alerts["per_device"]} == {
        ("RTR-602", 2),
        ("RTR-101", 1),
        ("SW-603", 1),
        ("SRV-603", 1),
    }
    assert [(a["device_id"], a["message"]) for a in alerts["latest"]] == [
        ("SRV-603", f"{DEMO_MARKER} Backup service not responding"),
        ("RTR-602", f"{DEMO_MARKER} High packet loss on WAN link"),
        ("SW-603", f"{DEMO_MARKER} Port channel degraded"),
        ("RTR-101", REAL_ALERT),
    ]
