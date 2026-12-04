import ipaddress
import unicodedata
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)

from app.config import MAX_DEVICE_ID_LENGTH, MAX_DEVICE_NAME_LENGTH

DeviceType = Literal["router", "switch", "server"]
DeviceStatus = Literal["online", "offline"]


def _reject_control_characters(value: str) -> str:
    if any(unicodedata.category(character) == "Cc" for character in value):
        raise ValueError("must not contain control characters such as line breaks")
    return value


def _reject_slash(value: str) -> str:
    if "/" in value:
        raise ValueError("must not contain '/' (the device could not be fetched by URL)")
    return value


DeviceId = Annotated[
    str,
    StringConstraints(min_length=1, max_length=MAX_DEVICE_ID_LENGTH),
    AfterValidator(_reject_control_characters),
    AfterValidator(_reject_slash),
]
DeviceName = Annotated[
    str,
    StringConstraints(min_length=1, max_length=MAX_DEVICE_NAME_LENGTH),
    AfterValidator(_reject_control_characters),
]


class DeviceCreate(BaseModel):
    model_config = ConfigDict(
        # Blank or padded text must not become a device ID, name or address.
        str_strip_whitespace=True,
        json_schema_extra={
            "examples": [
                {
                    "device_id": "RTR-101",
                    "name": "Branch Router",
                    "device_type": "router",
                    "ip_address": "192.168.10.1",
                    "status": "online",
                }
            ]
        },
    )

    device_id: DeviceId
    name: DeviceName
    device_type: DeviceType
    ip_address: str
    status: DeviceStatus = "online"

    @field_validator("ip_address")
    @classmethod
    def validate_ipv4(cls, value: str) -> str:
        try:
            ipaddress.IPv4Address(value)
        except ipaddress.AddressValueError as exc:
            raise ValueError("ip_address must be a valid IPv4 address") from exc
        return value


class DeviceResponse(DeviceCreate):
    # Stored records are returned exactly as saved; only new input is trimmed.
    model_config = ConfigDict(str_strip_whitespace=False)

    # The length and character rules apply to new input only. A device stored before they
    # existed must still be returned, not turn into a 500.
    device_id: str = Field(min_length=1)
    name: str = Field(min_length=1)


class DeviceSummary(BaseModel):
    total_devices: int
    online_count: int
    offline_count: int
    device_types: list[str]


class DeviceProbeResponse(BaseModel):
    device_id: str
    reachable: bool
    simulated: bool


class StatusUpdate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"status": "offline"}]}
    )

    status: DeviceStatus


class AlertResponse(BaseModel):
    device_id: str
    message: str
    timestamp: datetime


class TypeBreakdown(BaseModel):
    device_type: str
    total: int
    online: int
    offline: int


class DeviceCounts(BaseModel):
    total: int
    online: int
    offline: int
    offline_without_alerts: int = Field(
        description="Offline devices with no alert on record (offline does not imply an alert)."
    )
    needing_attention: int = Field(
        description="Devices that are offline or have repeated alerts."
    )
    by_type: list[TypeBreakdown] = Field(
        description="Online and offline devices per type; every known type is listed."
    )


class DeviceAlertCount(BaseModel):
    device_id: str
    device_name: str
    alert_count: int


class LatestAlert(BaseModel):
    id: int
    device_id: str
    device_name: str
    message: str
    timestamp: datetime


class AlertAnalytics(BaseModel):
    total: int
    devices_without_alerts: int
    per_device: list[DeviceAlertCount] = Field(
        description="Alert count of every device that has alerts, most alerts first."
    )
    repeated_devices: list[DeviceAlertCount] = Field(
        description="Devices with at least the repeated-alert threshold of alerts."
    )
    latest: list[LatestAlert] = Field(
        description="The newest alert of each device, newest first (at most five)."
    )


class DeviceAnalyticsResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "devices": {
                        "total": 3,
                        "online": 2,
                        "offline": 1,
                        "offline_without_alerts": 0,
                        "needing_attention": 1,
                        "by_type": [
                            {"device_type": "router", "total": 2, "online": 1, "offline": 1},
                            {"device_type": "switch", "total": 1, "online": 1, "offline": 0},
                            {"device_type": "server", "total": 0, "online": 0, "offline": 0},
                        ],
                    },
                    "alerts": {
                        "total": 2,
                        "devices_without_alerts": 2,
                        "per_device": [
                            {"device_id": "RTR-101", "device_name": "Branch Router", "alert_count": 2}
                        ],
                        "repeated_devices": [
                            {"device_id": "RTR-101", "device_name": "Branch Router", "alert_count": 2}
                        ],
                        "latest": [
                            {
                                "id": 2,
                                "device_id": "RTR-101",
                                "device_name": "Branch Router",
                                "message": "Device RTR-101 changed from online to offline.",
                                "timestamp": "2026-12-04T04:32:30.336416Z",
                            }
                        ],
                    },
                }
            ]
        }
    )

    devices: DeviceCounts
    alerts: AlertAnalytics
