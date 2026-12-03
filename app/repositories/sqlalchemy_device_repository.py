from datetime import timezone

from sqlalchemy import literal_column, select
from sqlalchemy.orm import Session

from app.db.models import AlertRow, DeviceRow
from app.models import AlertResponse, DeviceCreate, DeviceResponse, DeviceStatus


def _to_device(row: DeviceRow) -> DeviceResponse:
    return DeviceResponse(
        device_id=row.device_id,
        name=row.name,
        device_type=row.device_type,
        ip_address=row.ip_address,
        status=row.status,
    )


def _to_alert(row: AlertRow) -> AlertResponse:
    # SQLite does not keep tzinfo; alerts are always stored as UTC.
    timestamp = row.timestamp
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    return AlertResponse(
        device_id=row.device_id, message=row.message, timestamp=timestamp
    )


class SQLAlchemyDeviceRepository:
    """Stages writes on the session; the get_session() dependency commits."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add_device(self, device: DeviceCreate) -> DeviceResponse:
        row = DeviceRow(**device.model_dump())
        self._session.add(row)
        self._session.flush()
        return _to_device(row)

    def list_devices(self) -> list[DeviceResponse]:
        # rowid keeps insertion order, matching the in-memory repository.
        statement = select(DeviceRow).order_by(literal_column("devices.rowid"))
        return [_to_device(row) for row in self._session.scalars(statement)]

    def get_device(self, device_id: str) -> DeviceResponse | None:
        row = self._session.get(DeviceRow, device_id)
        return _to_device(row) if row is not None else None

    def update_status(
        self, device_id: str, status: DeviceStatus
    ) -> DeviceResponse | None:
        row = self._session.get(DeviceRow, device_id)
        if row is None:
            return None
        row.status = status
        self._session.flush()
        return _to_device(row)

    def save_alert(self, alert: AlertResponse) -> None:
        self._session.add(AlertRow(**alert.model_dump()))
        self._session.flush()

    def list_alerts(self) -> list[AlertResponse]:
        statement = select(AlertRow).order_by(AlertRow.id)
        return [_to_alert(row) for row in self._session.scalars(statement)]
