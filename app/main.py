from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.db.database import init_db
from app.routes.devices import router
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="NetPulse",
        description="SQLite-backed network device monitoring API",
        lifespan=lifespan,
    )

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
