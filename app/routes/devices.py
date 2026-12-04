from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, Query, status
from fastapi.concurrency import run_in_threadpool

from app.auth import require_admin
from app.config import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE
from app.dependencies import get_device_service
from app.models import (
    AlertResponse,
    DeviceCreate,
    DeviceProbeResponse,
    DeviceResponse,
    DeviceStatus,
    DeviceSummary,
    DeviceType,
    StatusUpdate,
)
from app.services.device_service import DeviceService
from app.services.probe import simulate_device_probe

router = APIRouter()
logger = structlog.get_logger("netpulse.routes")
ServiceDep = Annotated[DeviceService, Depends(get_device_service)]
ADMIN_ONLY = {403: {"description": "The signed-in user is not an admin."}}


# Every route in this module needs a signed-in user (applied where the router is included
# in app/main.py). Registering a device and changing its status also need the admin role.
@router.post(
    "/devices",
    response_model=DeviceResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
    responses={
        409: {"description": "A device with this ID already exists."},
        **ADMIN_ONLY,
    },
)
def register_device(device: DeviceCreate, service: ServiceDep) -> DeviceResponse:
    logger.info("device_registration_requested", device_id=device.device_id)
    return service.register(device)


@router.get("/devices", response_model=list[DeviceResponse])
def list_devices(
    service: ServiceDep,
    device_status: Annotated[
        DeviceStatus | None,
        Query(alias="status", description="Only devices with this status."),
    ] = None,
    device_type: Annotated[
        DeviceType | None, Query(description="Only devices of this type.")
    ] = None,
    search: Annotated[
        str | None,
        Query(
            max_length=100,
            description=(
                "Case-insensitive text to find in the device name, "
                "device ID or IP address."
            ),
        ),
    ] = None,
    limit: Annotated[
        int | None,
        Query(
            ge=1,
            le=MAX_PAGE_SIZE,
            description=(
                f"Maximum devices to return (1-{MAX_PAGE_SIZE}). "
                "Without limit and offset, all matches are returned."
            ),
        ),
    ] = None,
    offset: Annotated[
        int | None,
        Query(
            ge=0,
            description=(
                "Matching devices to skip, in device_id order. "
                f"Without limit, {DEFAULT_PAGE_SIZE} devices are returned."
            ),
        ),
    ] = None,
) -> list[DeviceResponse]:
    return service.list_devices(
        status=device_status,
        device_type=device_type,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.get("/devices/summary", response_model=DeviceSummary)
def get_device_summary(service: ServiceDep) -> DeviceSummary:
    return service.get_device_summary()


@router.get(
    "/devices/{device_id}",
    response_model=DeviceResponse,
    responses={404: {"description": "Device not found."}},
)
def get_device(device_id: str, service: ServiceDep) -> DeviceResponse:
    return service.get_device(device_id)


@router.get(
    "/devices/{device_id}/probe",
    response_model=DeviceProbeResponse,
    responses={404: {"description": "Device not found."}},
)
async def probe_device(
    device_id: str, service: ServiceDep
) -> DeviceProbeResponse:
    # The database lookup is blocking; keep it off the event loop.
    await run_in_threadpool(service.get_device, device_id)
    return DeviceProbeResponse(**await simulate_device_probe(device_id))


@router.patch(
    "/devices/{device_id}/status",
    response_model=DeviceResponse,
    dependencies=[Depends(require_admin)],
    responses={404: {"description": "Device not found."}, **ADMIN_ONLY},
)
def update_device_status(
    device_id: str, update: StatusUpdate, service: ServiceDep
) -> DeviceResponse:
    return service.update_status(device_id, update.status)


@router.get("/alerts", response_model=list[AlertResponse])
def list_alerts(service: ServiceDep) -> list[AlertResponse]:
    return service.list_alerts()
