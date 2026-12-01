from fastapi import FastAPI

from app.repositories.device_repository import InMemoryDeviceRepository
from app.routes.devices import router
from app.services.device_service import DeviceService


def create_app(
    repository: InMemoryDeviceRepository | None = None,
) -> FastAPI:
    app = FastAPI(title="NetPulse", description="In-memory network device monitoring API")
    app.state.repository = repository or InMemoryDeviceRepository()
    app.state.device_service = DeviceService(app.state.repository)
    app.include_router(router)
    return app


app = create_app()
