from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.repositories.contracts import DeviceRepository
from app.repositories.device_repository import InMemoryDeviceRepository
from app.routes.devices import router
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)


def create_app(
    repository: DeviceRepository | None = None,
) -> FastAPI:
    app = FastAPI(title="NetPulse", description="In-memory network device monitoring API")
    app.state.repository = repository or InMemoryDeviceRepository()
    app.state.device_service = DeviceService(app.state.repository)

    @app.exception_handler(DeviceAlreadyExistsError)
    async def device_already_exists_handler(
        request: Request, exc: DeviceAlreadyExistsError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=409,
            content={"detail": f"Device '{exc}' already exists."},
        )

    @app.exception_handler(DeviceNotFoundError)
    async def device_not_found_handler(
        request: Request, exc: DeviceNotFoundError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content={"detail": f"Device '{exc}' not found."},
        )

    app.include_router(router)
    return app


app = create_app()
