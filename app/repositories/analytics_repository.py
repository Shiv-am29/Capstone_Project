"""Read-only analytics queries over the devices and alerts tables.

Tables and columns used:
  devices(device_id PK, name, device_type, ip_address, status)
  alerts(id PK, device_id, message, timestamp)
alerts.device_id refers to devices.device_id, but the database has no foreign-key
constraint, so every join below is written out explicitly. An index on
alerts(device_id, timestamp) serves the joins and the latest-alert subquery.

Each query is a plain statement returned by a function, so tests and
scripts/explain_analytics.py can inspect the exact SQL. Nothing here writes.
"""

from datetime import datetime, timezone

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.config import LATEST_ALERT_LIMIT, REPEATED_ALERT_THRESHOLD
from app.db.models import AlertRow, DeviceRow
from app.models import DeviceAlertCount, LatestAlert
from app.repositories.contracts import StatusCounts, TypeStatusCount


def device_status_totals() -> Select:
    """COUNT with conditional aggregation: total, online and offline devices."""
    return select(
        func.count().label("total"),
        func.count().filter(DeviceRow.status == "online").label("online"),
        func.count().filter(DeviceRow.status == "offline").label("offline"),
    ).select_from(DeviceRow)


def device_type_status_counts() -> Select:
    """GROUP BY: how many devices there are per type and status."""
    return (
        select(DeviceRow.device_type, DeviceRow.status, func.count().label("devices"))
        .group_by(DeviceRow.device_type, DeviceRow.status)
        .order_by(DeviceRow.device_type, DeviceRow.status)
    )


def alert_total() -> Select:
    """COUNT of every alert row."""
    return select(func.count(AlertRow.id))


def alert_counts_by_device(min_alerts: int = 1) -> Select:
    """INNER JOIN + GROUP BY + HAVING + ORDER BY.

    An inner join drops devices without alerts. HAVING keeps the devices with at least
    `min_alerts` alerts, so min_alerts=REPEATED_ALERT_THRESHOLD finds repeat offenders.
    """
    return (
        select(
            DeviceRow.device_id,
            DeviceRow.name.label("device_name"),
            func.count(AlertRow.id).label("alert_count"),
        )
        .join(AlertRow, AlertRow.device_id == DeviceRow.device_id)
        .group_by(DeviceRow.device_id, DeviceRow.name)
        .having(func.count(AlertRow.id) >= min_alerts)
        .order_by(func.count(AlertRow.id).desc(), DeviceRow.device_id)
    )


def devices_without_alerts() -> Select:
    """LEFT OUTER JOIN anti-join: devices that have no alert row at all."""
    return (
        select(func.count())
        .select_from(DeviceRow)
        .outerjoin(AlertRow, AlertRow.device_id == DeviceRow.device_id)
        .where(AlertRow.id.is_(None))
    )


def offline_devices_without_alerts() -> Select:
    """AND: offline devices with no alert row. Going offline does not always leave one."""
    return (
        select(func.count())
        .select_from(DeviceRow)
        .outerjoin(AlertRow, AlertRow.device_id == DeviceRow.device_id)
        .where(and_(DeviceRow.status == "offline", AlertRow.id.is_(None)))
    )


def devices_needing_attention(
    min_repeated_alerts: int = REPEATED_ALERT_THRESHOLD,
) -> Select:
    """OR plus a HAVING subquery: devices that are offline or have repeated alerts."""
    repeat_offenders = (
        select(AlertRow.device_id)
        .group_by(AlertRow.device_id)
        .having(func.count(AlertRow.id) >= min_repeated_alerts)
    )
    return (
        select(func.count())
        .select_from(DeviceRow)
        .where(
            or_(
                DeviceRow.status == "offline",
                DeviceRow.device_id.in_(repeat_offenders),
            )
        )
    )


def latest_alert_per_device(limit: int = LATEST_ALERT_LIMIT) -> Select:
    """Latest-alert subquery: each device's newest alert, newest first.

    For one device the correlated scalar subquery picks the alert with the latest
    timestamp (ties go to the highest id); the outer INNER JOIN then fetches that alert.
    The query is driven by devices, so its cost follows the number of devices, not of
    alerts, as long as the alerts index exists.
    """
    newer = aliased(AlertRow)
    latest_alert_id = (
        select(newer.id)
        .where(newer.device_id == DeviceRow.device_id)
        .order_by(newer.timestamp.desc(), newer.id.desc())
        .limit(1)
        .correlate(DeviceRow)
        .scalar_subquery()
    )
    return (
        select(
            AlertRow.id,
            AlertRow.device_id,
            DeviceRow.name.label("device_name"),
            AlertRow.message,
            AlertRow.timestamp,
        )
        .select_from(DeviceRow)
        .join(AlertRow, AlertRow.id == latest_alert_id)
        .order_by(AlertRow.timestamp.desc(), AlertRow.id.desc())
        .limit(limit)
    )


def analytics_queries() -> dict[str, Select]:
    """Every analytics query by name, for scripts/explain_analytics.py."""
    return {
        "device totals (COUNT, conditional aggregation)": device_status_totals(),
        "devices by type and status (GROUP BY)": device_type_status_counts(),
        "alert total (COUNT)": alert_total(),
        "alerts per device (INNER JOIN, GROUP BY, ORDER BY)": alert_counts_by_device(),
        "repeated-alert devices (HAVING)": alert_counts_by_device(
            REPEATED_ALERT_THRESHOLD
        ),
        "devices without alerts (LEFT OUTER JOIN)": devices_without_alerts(),
        "offline devices without alerts (AND)": offline_devices_without_alerts(),
        "devices needing attention (OR, HAVING subquery)": devices_needing_attention(),
        "latest alert per device (correlated subquery)": latest_alert_per_device(),
    }


def _as_utc(value: datetime) -> datetime:
    # SQLite does not keep tzinfo; alert timestamps are always stored as UTC.
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


class SQLAlchemyAnalyticsRepository:
    """Runs the analytics SELECT statements on the request's session."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def count_devices(self) -> StatusCounts:
        row = self._session.execute(device_status_totals()).one()
        return StatusCounts(total=row.total, online=row.online, offline=row.offline)

    def count_devices_by_type_and_status(self) -> list[TypeStatusCount]:
        return [
            TypeStatusCount(row.device_type, row.status, row.devices)
            for row in self._session.execute(device_type_status_counts())
        ]

    def count_offline_devices_without_alerts(self) -> int:
        return self._session.scalar(offline_devices_without_alerts()) or 0

    def count_devices_needing_attention(self, min_repeated_alerts: int) -> int:
        return (
            self._session.scalar(devices_needing_attention(min_repeated_alerts)) or 0
        )

    def count_alerts(self) -> int:
        return self._session.scalar(alert_total()) or 0

    def count_devices_without_alerts(self) -> int:
        return self._session.scalar(devices_without_alerts()) or 0

    def alert_counts_by_device(self, min_alerts: int = 1) -> list[DeviceAlertCount]:
        return [
            DeviceAlertCount(
                device_id=row.device_id,
                device_name=row.device_name,
                alert_count=row.alert_count,
            )
            for row in self._session.execute(alert_counts_by_device(min_alerts))
        ]

    def latest_alert_per_device(self, limit: int) -> list[LatestAlert]:
        return [
            LatestAlert(
                id=row.id,
                device_id=row.device_id,
                device_name=row.device_name,
                message=row.message,
                timestamp=_as_utc(row.timestamp),
            )
            for row in self._session.execute(latest_alert_per_device(limit))
        ]
