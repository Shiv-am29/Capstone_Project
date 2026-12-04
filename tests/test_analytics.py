from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event, inspect, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.database import init_db
from app.db.models import AlertRow, DeviceRow
from app.models import AlertResponse, DeviceCreate
from app.repositories.analytics_repository import (
    SQLAlchemyAnalyticsRepository,
    analytics_queries,
)
from app.repositories.contracts import StatusCounts, TypeStatusCount
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.analytics_service import AnalyticsService

BASE = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


def add_device(
    session: Session,
    device_id: str,
    device_type: str = "router",
    status: str = "online",
) -> None:
    SQLAlchemyDeviceRepository(session).add_device(
        DeviceCreate(
            device_id=device_id,
            name=f"{device_id} name",
            device_type=device_type,
            ip_address="10.0.0.1",
            status=status,
        )
    )


def add_alert(
    session: Session, device_id: str, minutes: int, message: str | None = None
) -> None:
    SQLAlchemyDeviceRepository(session).save_alert(
        AlertResponse(
            device_id=device_id,
            message=message or f"alert {minutes}",
            timestamp=BASE + timedelta(minutes=minutes),
        )
    )


@pytest.fixture
def session(session_factory: sessionmaker[Session]) -> Session:
    with session_factory() as open_session:
        yield open_session


@pytest.fixture
def populated(session: Session) -> Session:
    """Five devices; RTR-1 has 3 alerts, SW-1 has 2, SRV-1 has 1, the others none."""
    add_device(session, "RTR-1", "router", "offline")
    add_device(session, "RTR-2", "router", "online")
    add_device(session, "SW-1", "switch", "online")
    add_device(session, "SW-2", "switch", "offline")
    add_device(session, "SRV-1", "server", "offline")
    for minutes, device_id in (
        (10, "RTR-1"),
        (20, "SW-1"),
        (30, "RTR-1"),
        (40, "SW-1"),
        (50, "RTR-1"),
        (60, "SRV-1"),
    ):
        add_alert(session, device_id, minutes)
    return session


def analytics(session: Session):
    return AnalyticsService(SQLAlchemyAnalyticsRepository(session)).device_analytics()


def test_group_by_counts_devices_per_type_and_status(populated: Session) -> None:
    repository = SQLAlchemyAnalyticsRepository(populated)

    assert repository.count_devices() == StatusCounts(total=5, online=2, offline=3)
    assert repository.count_devices_by_type_and_status() == [
        TypeStatusCount("router", "offline", 1),
        TypeStatusCount("router", "online", 1),
        TypeStatusCount("server", "offline", 1),
        TypeStatusCount("switch", "offline", 1),
        TypeStatusCount("switch", "online", 1),
    ]
    assert repository.count_alerts() == 6


def test_inner_join_counts_alerts_per_device_without_devices_lacking_alerts(
    populated: Session,
) -> None:
    counts = SQLAlchemyAnalyticsRepository(populated).alert_counts_by_device()

    assert [(c.device_id, c.device_name, c.alert_count) for c in counts] == [
        ("RTR-1", "RTR-1 name", 3),
        ("SW-1", "SW-1 name", 2),
        ("SRV-1", "SRV-1 name", 1),
    ]


@pytest.mark.parametrize(
    ("threshold", "expected"),
    [(1, ["RTR-1", "SW-1", "SRV-1"]), (2, ["RTR-1", "SW-1"]), (3, ["RTR-1"]), (4, [])],
)
def test_having_keeps_only_devices_with_enough_alerts(
    populated: Session, threshold: int, expected: list[str]
) -> None:
    counts = SQLAlchemyAnalyticsRepository(populated).alert_counts_by_device(threshold)

    assert [c.device_id for c in counts] == expected


def test_left_outer_join_and_or_conditions(populated: Session) -> None:
    repository = SQLAlchemyAnalyticsRepository(populated)

    assert repository.count_devices_without_alerts() == 2  # RTR-2 and SW-2
    assert repository.count_offline_devices_without_alerts() == 1  # AND: only SW-2
    # OR: offline (RTR-1, SW-2, SRV-1) or repeated (RTR-1, SW-1), each counted once.
    assert repository.count_devices_needing_attention(2) == 4
    assert repository.count_devices_needing_attention(3) == 3
    assert repository.count_devices_needing_attention(4) == 3


def test_latest_alert_subquery_returns_each_devices_newest_alert(
    populated: Session,
) -> None:
    repository = SQLAlchemyAnalyticsRepository(populated)

    latest = repository.latest_alert_per_device(5)

    assert [(a.device_id, a.message) for a in latest] == [
        ("SRV-1", "alert 60"),
        ("RTR-1", "alert 50"),
        ("SW-1", "alert 40"),
    ]
    assert latest[0].device_name == "SRV-1 name"
    assert latest[0].timestamp == BASE + timedelta(minutes=60)
    assert [a.device_id for a in repository.latest_alert_per_device(2)] == [
        "SRV-1",
        "RTR-1",
    ]


def test_latest_alert_follows_timestamps_and_breaks_ties_by_id(
    session: Session,
) -> None:
    add_device(session, "RTR-1")
    add_device(session, "SW-1", "switch")
    # RTR-1: the newest alert by time was stored first, so it is not the highest id.
    add_alert(session, "RTR-1", 50, "newest by time, stored first")
    add_alert(session, "RTR-1", 10, "older, stored later")
    # SW-1: two alerts at the same moment; the higher id wins.
    add_alert(session, "SW-1", 70, "tie, stored first")
    add_alert(session, "SW-1", 70, "tie, higher id")

    latest = SQLAlchemyAnalyticsRepository(session).latest_alert_per_device(5)

    assert [(a.device_id, a.message) for a in latest] == [
        ("SW-1", "tie, higher id"),
        ("RTR-1", "newest by time, stored first"),
    ]


def test_empty_database_gives_zeroes_and_empty_lists(session: Session) -> None:
    result = analytics(session)

    assert result.devices.total == result.devices.online == result.devices.offline == 0
    assert result.devices.offline_without_alerts == result.devices.needing_attention == 0
    assert [t.model_dump() for t in result.devices.by_type] == [
        {"device_type": "router", "total": 0, "online": 0, "offline": 0},
        {"device_type": "switch", "total": 0, "online": 0, "offline": 0},
        {"device_type": "server", "total": 0, "online": 0, "offline": 0},
    ]
    assert result.alerts.model_dump() == {
        "total": 0,
        "devices_without_alerts": 0,
        "per_device": [],
        "repeated_devices": [],
        "latest": [],
    }


def test_devices_without_any_alert_are_handled(session: Session) -> None:
    add_device(session, "RTR-1", "router", "offline")
    add_device(session, "SW-1", "switch", "online")

    result = analytics(session)

    assert result.alerts.total == 0
    assert result.alerts.devices_without_alerts == 2
    assert result.alerts.per_device == result.alerts.latest == []
    assert result.devices.offline_without_alerts == 1  # offline does not imply an alert
    assert result.devices.needing_attention == 1


def test_by_type_lists_every_known_type_and_any_other_type_found(
    session: Session,
) -> None:
    add_device(session, "SW-1", "switch", "online")
    # A row written outside the API, with a type the API does not accept.
    session.add(
        DeviceRow(
            device_id="FW-1",
            name="Firewall",
            device_type="firewall",
            ip_address="10.0.0.9",
            status="offline",
        )
    )
    session.flush()

    by_type = analytics(session).devices.by_type

    assert [t.device_type for t in by_type] == ["router", "switch", "server", "firewall"]
    assert (by_type[1].total, by_type[1].online, by_type[1].offline) == (1, 1, 0)
    assert (by_type[3].total, by_type[3].online, by_type[3].offline) == (1, 0, 1)


def test_alerts_of_unknown_devices_count_only_in_the_total(session: Session) -> None:
    add_device(session, "RTR-1")
    add_alert(session, "RTR-1", 10)
    add_alert(session, "GONE-1", 20)  # alerts have no foreign key to devices

    result = analytics(session)

    assert result.alerts.total == 2
    assert [d.device_id for d in result.alerts.per_device] == ["RTR-1"]
    assert [a.device_id for a in result.alerts.latest] == ["RTR-1"]


def test_analytics_only_reads_and_changes_nothing(
    engine: Engine, session_factory: sessionmaker[Session]
) -> None:
    def snapshot(session: Session) -> tuple[list, list]:
        devices = session.execute(select(DeviceRow).order_by(DeviceRow.device_id))
        alerts = session.execute(select(AlertRow).order_by(AlertRow.id))
        return (
            [(d.device_id, d.name, d.status) for d in devices.scalars()],
            [(a.id, a.device_id, a.message, a.timestamp) for a in alerts.scalars()],
        )

    with session_factory() as session:
        add_device(session, "RTR-1", "router", "offline")
        add_alert(session, "RTR-1", 10)
        add_alert(session, "RTR-1", 20)
        session.commit()
    statements: list[str] = []
    event.listen(
        engine,
        "before_cursor_execute",
        lambda conn, cursor, statement, params, context, many: statements.append(
            statement
        ),
    )

    with session_factory() as session:
        before = snapshot(session)
        statements.clear()
        analytics(session)
        assert not (session.new or session.dirty or session.deleted)
        assert snapshot(session) == before

    assert statements
    # The 2 snapshots add 4 SELECTs; every statement run is a read.
    assert all(sql.lstrip().upper().startswith("SELECT") for sql in statements)


def explain(session: Session, statement) -> str:
    sql = str(
        statement.compile(
            dialect=session.get_bind().dialect, compile_kwargs={"literal_binds": True}
        )
    )
    rows = session.connection().exec_driver_sql("EXPLAIN QUERY PLAN " + sql).all()
    return "\n".join(row[3] for row in rows)


@pytest.mark.parametrize(
    "name",
    [
        "alerts per device (INNER JOIN, GROUP BY, ORDER BY)",
        "repeated-alert devices (HAVING)",
        "devices without alerts (LEFT OUTER JOIN)",
        "devices needing attention (OR, HAVING subquery)",
        "latest alert per device (correlated subquery)",
    ],
)
def test_alert_queries_are_planned_with_the_alerts_index(
    populated: Session, name: str
) -> None:
    assert "ix_alerts_device_id_timestamp" in explain(populated, analytics_queries()[name])


def test_init_db_adds_the_alerts_index_to_an_existing_database(tmp_path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'before_the_index.db'}")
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
            "INSERT INTO alerts (device_id, message, timestamp) "
            "VALUES ('RTR-1', 'kept', '2026-12-01 12:00:00.000000')"
        )
    assert inspect(engine).get_indexes("alerts") == []

    init_db(engine)
    init_db(engine)  # safe to repeat

    assert [i["name"] for i in inspect(engine).get_indexes("alerts")] == [
        "ix_alerts_device_id_timestamp"
    ]
    with engine.connect() as connection:
        rows = connection.exec_driver_sql("SELECT message FROM alerts").all()
    assert rows == [("kept",)]
    engine.dispose()


def register(client: TestClient, device_id: str, device_type: str, status: str) -> None:
    response = client.post(
        "/devices",
        json={
            "device_id": device_id,
            "name": f"{device_id} name",
            "device_type": device_type,
            "ip_address": "10.0.0.1",
            "status": status,
        },
    )
    assert response.status_code == 201


def test_analytics_endpoint_on_an_empty_database(client: TestClient) -> None:
    response = client.get("/analytics/devices")

    assert response.status_code == 200
    body = response.json()
    assert body["devices"]["total"] == 0
    assert [t["device_type"] for t in body["devices"]["by_type"]] == [
        "router",
        "switch",
        "server",
    ]
    assert body["alerts"] == {
        "total": 0,
        "devices_without_alerts": 0,
        "per_device": [],
        "repeated_devices": [],
        "latest": [],
    }


def test_analytics_endpoint_reports_alerts_created_by_real_status_changes(
    client: TestClient,
) -> None:
    register(client, "RTR-101", "router", "online")
    register(client, "RTR-102", "router", "offline")  # registered offline: no alert
    register(client, "SW-102", "switch", "online")
    register(client, "SRV-301", "server", "online")
    for device_id, status in (
        ("RTR-101", "offline"),
        ("RTR-101", "online"),
        ("RTR-101", "offline"),  # second alert for the same device
        ("SRV-301", "offline"),
    ):
        client.patch(f"/devices/{device_id}/status", json={"status": status})
    before = (client.get("/devices").json(), client.get("/alerts").json())

    response = client.get("/analytics/devices", headers={"X-Request-ID": "lab-trace-701"})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "lab-trace-701"
    body = response.json()
    assert set(body) == {"devices", "alerts"}
    assert body["devices"] == {
        "total": 4,
        "online": 1,
        "offline": 3,
        "offline_without_alerts": 1,
        "needing_attention": 3,
        "by_type": [
            {"device_type": "router", "total": 2, "online": 0, "offline": 2},
            {"device_type": "switch", "total": 1, "online": 1, "offline": 0},
            {"device_type": "server", "total": 1, "online": 0, "offline": 1},
        ],
    }
    alerts = body["alerts"]
    assert alerts["total"] == 3
    assert alerts["devices_without_alerts"] == 2
    assert [(d["device_id"], d["alert_count"]) for d in alerts["per_device"]] == [
        ("RTR-101", 2),
        ("SRV-301", 1),
    ]
    assert [(d["device_id"], d["device_name"], d["alert_count"]) for d in alerts["repeated_devices"]] == [
        ("RTR-101", "RTR-101 name", 2)
    ]
    assert [(a["device_id"], a["device_name"]) for a in alerts["latest"]] == [
        ("SRV-301", "SRV-301 name"),
        ("RTR-101", "RTR-101 name"),
    ]
    assert set(alerts["latest"][0]) == {"id", "device_id", "device_name", "message", "timestamp"}
    assert alerts["latest"][0]["timestamp"].endswith(("Z", "+00:00"))
    # Read-only: devices and alerts are exactly as they were.
    assert (client.get("/devices").json(), client.get("/alerts").json()) == before
    assert client.get("/analytics/devices").json() == body
