from fastapi import APIRouter, HTTPException, Request, status

from app.models import (
    AlertResponse,
    DeviceCreate,
    DeviceResponse,
    StatusUpdate,
)
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)

router = APIRouter()


def _service(request: Request) -> DeviceService:
    return request.app.state.device_service


@router.post(
    "/devices",
    response_model=DeviceResponse,
    status_code=status.HTTP_201_CREATED,
    responses={409: {"description": "A device with this ID already exists."}},
)
def register_device(device: DeviceCreate, request: Request) -> DeviceResponse:
    try:
        return _service(request).register(device)
    except DeviceAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Device '{exc}' already exists.",
        ) from exc


@router.get("/devices", response_model=list[DeviceResponse])
def list_devices(request: Request) -> list[DeviceResponse]:
    return _service(request).list_devices()


@router.get(
    "/devices/{device_id}",
    response_model=DeviceResponse,
    responses={404: {"description": "Device not found."}},
)
def get_device(device_id: str, request: Request) -> DeviceResponse:
    try:
        return _service(request).get(device_id)
    except DeviceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device '{exc}' not found.",
        ) from exc


@router.patch(
    "/devices/{device_id}/status",
    response_model=DeviceResponse,
    responses={404: {"description": "Device not found."}},
)
def update_device_status(
    device_id: str, update: StatusUpdate, request: Request
) -> DeviceResponse:
    try:
        return _service(request).update_status(device_id, update.status)
    except DeviceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device '{exc}' not found.",
        ) from exc


@router.get("/alerts", response_model=list[AlertResponse])
def list_alerts(request: Request) -> list[AlertResponse]:
    return _service(request).list_alerts()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
