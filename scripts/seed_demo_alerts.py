"""Add, or remove, a few clearly marked DEMO alerts in the NetPulse SQLite database.

Run from any directory (the default database is the project's netpulse.db):

    python scripts/seed_demo_alerts.py             back up, then add the demo alerts
    python scripts/seed_demo_alerts.py --dry-run   show what would change; write nothing
    python scripts/seed_demo_alerts.py --cleanup   back up, then remove only the demo alerts

NetPulse records an alert only when an online device goes offline, so devices that
were seeded or registered as offline have none. These demo alerts give the analytics
JOIN / GROUP BY / HAVING / latest-alert queries something to show.

Safety rules:
  * Every demo alert message starts with "[DEMO]". Only the exact (device_id, message)
    pairs listed in DEMO_ALERTS are ever added or removed.
  * Repeatable: a pair that already exists is skipped, so running it again adds nothing.
  * The database is copied to backups/ (SQLite backup API) before the first write, and
    the copy is integrity-checked. Nothing is copied when there is nothing to change.
  * Device rows and every other alert are never modified, and the script never creates
    a database file or a table.
"""

import argparse
import sqlite3
import sys
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    # Lets `python scripts/seed_demo_alerts.py` import the app package.
    sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import (  # noqa: E402
    URL,
    ColumnElement,
    and_,
    create_engine,
    func,
    inspect,
    or_,
    select,
    text,
)
from sqlalchemy.orm import Session  # noqa: E402

from app.db.models import AlertRow, DeviceRow  # noqa: E402

DEMO_MARKER = "[DEMO]"
DEFAULT_DATABASE = PROJECT_ROOT / "netpulse.db"
DEFAULT_BACKUP_DIR = PROJECT_ROOT / "backups"


@dataclass(frozen=True)
class DemoAlert:
    device_id: str
    message: str
    minutes_ago: int  # the alert's timestamp is "now" minus this many minutes


# Oldest first, so the new alert ids rise together with the timestamps. RTR-602 gets
# two alerts (the repeated-alert device). All three devices are the offline devices
# created by scripts/seed_devices.py, none of which has an alert of its own.
DEMO_ALERTS = (
    DemoAlert("RTR-602", f"{DEMO_MARKER} Uplink interface flapping", 90),
    DemoAlert("SW-603", f"{DEMO_MARKER} Port channel degraded", 60),
    DemoAlert("RTR-602", f"{DEMO_MARKER} High packet loss on WAN link", 30),
    DemoAlert("SRV-603", f"{DEMO_MARKER} Backup service not responding", 10),
)


class SeedError(Exception):
    """The database is not in a state this script is willing to touch."""


@dataclass(frozen=True)
class SeedPlan:
    to_insert: tuple[DemoAlert, ...]
    already_present: tuple[tuple[DemoAlert, int], ...]  # the alert and its existing id
    missing_device: tuple[DemoAlert, ...]


@dataclass(frozen=True)
class Counts:
    devices: int
    alerts: int
    demo_alerts: int

    def __str__(self) -> str:
        return (
            f"{self.devices} devices, {self.alerts} alerts "
            f"({self.demo_alerts} demo, {self.alerts - self.demo_alerts} other)"
        )


def _demo_pairs() -> ColumnElement[bool]:
    """WHERE clause matching exactly the (device_id, message) pairs in DEMO_ALERTS."""
    return or_(
        *(
            and_(
                AlertRow.device_id == alert.device_id,
                AlertRow.message == alert.message,
            )
            for alert in DEMO_ALERTS
        )
    )


def count_rows(session: Session) -> Counts:
    return Counts(
        devices=session.scalar(select(func.count()).select_from(DeviceRow)) or 0,
        alerts=session.scalar(select(func.count(AlertRow.id))) or 0,
        demo_alerts=session.scalar(
            select(func.count(AlertRow.id)).where(_demo_pairs())
        )
        or 0,
    )


def plan_seed(session: Session) -> SeedPlan:
    """Decide what seeding would do. Only reads."""
    registered = set(
        session.scalars(
            select(DeviceRow.device_id).where(
                DeviceRow.device_id.in_({alert.device_id for alert in DEMO_ALERTS})
            )
        )
    )
    existing: dict[tuple[str, str], int] = {}
    for alert_id, device_id, message in session.execute(
        select(AlertRow.id, AlertRow.device_id, AlertRow.message)
        .where(_demo_pairs())
        .order_by(AlertRow.id)
    ):
        existing.setdefault((device_id, message), alert_id)

    to_insert: list[DemoAlert] = []
    already_present: list[tuple[DemoAlert, int]] = []
    missing_device: list[DemoAlert] = []
    for alert in DEMO_ALERTS:
        if alert.device_id not in registered:
            missing_device.append(alert)
        elif (alert.device_id, alert.message) in existing:
            already_present.append((alert, existing[(alert.device_id, alert.message)]))
        else:
            to_insert.append(alert)
    return SeedPlan(tuple(to_insert), tuple(already_present), tuple(missing_device))


def apply_seed(session: Session, plan: SeedPlan, now: datetime) -> list[AlertRow]:
    """Insert the planned alerts. The caller commits."""
    rows = [
        AlertRow(
            device_id=alert.device_id,
            message=alert.message,
            timestamp=now - timedelta(minutes=alert.minutes_ago),
        )
        for alert in plan.to_insert
    ]
    session.add_all(rows)
    session.flush()  # assigns the new alert ids
    return rows


def plan_cleanup(session: Session) -> list[AlertRow]:
    """The demo alerts that are present. Only reads."""
    return list(
        session.scalars(select(AlertRow).where(_demo_pairs()).order_by(AlertRow.id))
    )


def apply_cleanup(session: Session, rows: list[AlertRow]) -> None:
    """Delete exactly the given alert rows, by id. The caller commits."""
    for row in rows:
        session.delete(row)
    session.flush()


def backup_database(database: Path, backup_dir: Path, now: datetime) -> Path:
    """Copy the database into backup_dir with SQLite's online backup API.

    The source is opened read-only, an earlier backup is never overwritten, and the
    copy is integrity-checked (a copy that fails the check is deleted).
    """
    backup_dir = backup_dir.resolve()
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = now.strftime("%Y%m%d-%H%M%S")
    target = backup_dir / f"{database.stem}-{stamp}.db"
    suffix = 1
    while target.exists():
        target = backup_dir / f"{database.stem}-{stamp}-{suffix}.db"
        suffix += 1
    try:
        with (
            closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)) as source,
            closing(sqlite3.connect(target)) as copy,
        ):
            source.backup(copy)
        with closing(sqlite3.connect(f"{target.as_uri()}?mode=ro", uri=True)) as copy:
            verdict = copy.execute("PRAGMA integrity_check").fetchone()[0]
        if verdict != "ok":
            raise SeedError(f"the backup failed its integrity check: {verdict}")
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return target


def _describe(alert: DemoAlert) -> str:
    return f"{alert.device_id:<8} {alert.message}"


def _seed(
    session: Session,
    database: Path,
    backup_dir: Path,
    now: datetime,
    dry_run: bool,
) -> None:
    plan = plan_seed(session)
    for alert, alert_id in plan.already_present:
        print(f"  skipped       {_describe(alert)} (already present as alert #{alert_id})")
    for alert in plan.missing_device:
        print(f"  skipped       {_describe(alert)} (device is not registered)")

    if not plan.to_insert:
        print("Nothing to add: no backup made, nothing written.")
        return
    if dry_run:
        for alert in plan.to_insert:
            print(f"  would insert  {_describe(alert)}")
        print("Dry run: no backup made, nothing written.")
        return

    backup = backup_database(database, backup_dir, now)
    print(f"Backup:   {backup} (integrity_check: ok)")
    rows = apply_seed(session, plan, now)
    session.commit()
    for row in rows:
        print(f"  inserted      #{row.id:<4} {row.device_id:<8} {row.message}")
    print(
        f"Done: {len(rows)} inserted, "
        f"{len(plan.already_present) + len(plan.missing_device)} skipped."
    )


def _cleanup(
    session: Session,
    database: Path,
    backup_dir: Path,
    now: datetime,
    dry_run: bool,
) -> None:
    rows = plan_cleanup(session)
    if not rows:
        print("Nothing to remove: no demo alerts present; no backup made.")
        return
    if dry_run:
        for row in rows:
            print(f"  would remove  #{row.id:<4} {row.device_id:<8} {row.message}")
        print("Dry run: no backup made, nothing written.")
        return

    backup = backup_database(database, backup_dir, now)
    print(f"Backup:   {backup} (integrity_check: ok)")
    removed = [(row.id, row.device_id, row.message) for row in rows]
    apply_cleanup(session, rows)
    session.commit()
    for alert_id, device_id, message in removed:
        print(f"  removed       #{alert_id:<4} {device_id:<8} {message}")
    print(f"Done: {len(removed)} removed. Device rows and other alerts were not touched.")


def run(
    database: Path,
    *,
    cleanup: bool = False,
    dry_run: bool = False,
    backup_dir: Path = DEFAULT_BACKUP_DIR,
    now: datetime | None = None,
) -> None:
    now = now or datetime.now(UTC)
    database = database.resolve()
    if not database.is_file():
        # Checked first: connecting would otherwise create an empty database file.
        raise SeedError(
            f"no database file at {database}. Start the API or run "
            "scripts/seed_devices.py first."
        )

    engine = create_engine(URL.create("sqlite", database=str(database)))
    try:
        missing = {"devices", "alerts"} - set(inspect(engine).get_table_names())
        if missing:
            raise SeedError(
                f"{database} has no {', '.join(sorted(missing))} table; "
                "this script does not create tables."
            )
        with Session(engine) as session:
            print(f"Database: {database}")
            print(f"Before:   {count_rows(session)}")
            if cleanup:
                _cleanup(session, database, backup_dir, now, dry_run)
            else:
                _seed(session, database, backup_dir, now, dry_run)
            print(f"After:    {count_rows(session)}")
            verdict = session.execute(text("PRAGMA integrity_check")).scalar_one()
            print(f"Database integrity_check: {verdict}")
    finally:
        engine.dispose()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Add or remove clearly marked DEMO alerts in the NetPulse database."
    )
    parser.add_argument(
        "--cleanup",
        action="store_true",
        help="remove the demo alerts (and only those) instead of adding them",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="show what would change; make no backup and write nothing",
    )
    parser.add_argument(
        "--database",
        type=Path,
        default=DEFAULT_DATABASE,
        help="SQLite file to use (default: the project's netpulse.db)",
    )
    parser.add_argument(
        "--backup-dir",
        type=Path,
        default=DEFAULT_BACKUP_DIR,
        help="where backups are written (default: backups/ in the project)",
    )
    args = parser.parse_args(argv)
    try:
        run(
            args.database,
            cleanup=args.cleanup,
            dry_run=args.dry_run,
            backup_dir=args.backup_dir,
        )
    except SeedError as error:
        sys.exit(f"error: {error}")


if __name__ == "__main__":
    main()
