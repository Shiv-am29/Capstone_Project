"""Maps exceptions to HTTP responses.

Responses and log events here never contain a password, a token or a password hash.
Authentication failures give the client one generic message; the precise reason goes
to the log only.
"""

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.middleware.security_headers import SECURITY_HEADERS
from app.services.auth_service import (
    InvalidCredentialsError,
    InvalidTokenError,
    PermissionDeniedError,
)
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
)

logger = structlog.get_logger("netpulse.errors")
auth_logger = structlog.get_logger("netpulse.auth")

BEARER_CHALLENGE = {"WWW-Authenticate": "Bearer"}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DeviceAlreadyExistsError)
    async def device_already_exists_handler(
        request: Request, exc: DeviceAlreadyExistsError
    ) -> JSONResponse:
        logger.warning(
            "domain_error", error_type=type(exc).__name__, device_id=str(exc)
        )
        return JSONResponse(
            status_code=409,
            content={"detail": f"Device '{exc}' already exists."},
        )

    @app.exception_handler(DeviceNotFoundError)
    async def device_not_found_handler(
        request: Request, exc: DeviceNotFoundError
    ) -> JSONResponse:
        logger.warning(
            "domain_error", error_type=type(exc).__name__, device_id=str(exc)
        )
        return JSONResponse(
            status_code=404,
            content={"detail": f"Device '{exc}' not found."},
        )

    @app.exception_handler(InvalidCredentialsError)
    async def invalid_credentials_handler(
        request: Request, exc: InvalidCredentialsError
    ) -> JSONResponse:
        _log_authentication_failure(exc)
        # The same text for an unknown user, a wrong password and an inactive account.
        return JSONResponse(
            status_code=401,
            content={"detail": "Invalid username or password."},
            headers=BEARER_CHALLENGE,
        )

    @app.exception_handler(InvalidTokenError)
    async def invalid_token_handler(
        request: Request, exc: InvalidTokenError
    ) -> JSONResponse:
        _log_authentication_failure(exc)
        # The same text whether the token is missing, forged, expired or its user is gone.
        return JSONResponse(
            status_code=401,
            content={"detail": "Could not validate credentials."},
            headers=BEARER_CHALLENGE,
        )

    @app.exception_handler(PermissionDeniedError)
    async def permission_denied_handler(
        request: Request, exc: PermissionDeniedError
    ) -> JSONResponse:
        auth_logger.warning(
            "authorization_denied",
            user_id=exc.user_id,
            role=exc.role,
            required_role=exc.required_role,
        )
        return JSONResponse(
            status_code=403,
            content={"detail": "You do not have permission to perform this action."},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        # FastAPI's default body repeats each rejected value under "input". For a login
        # request that would send the submitted password straight back, so only where
        # (loc), what (msg) and which rule (type) are returned.
        errors = [
            {"loc": list(error["loc"]), "msg": error["msg"], "type": error["type"]}
            for error in exc.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": errors})

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        # request_id_middleware has already logged the exception with its stack trace.
        # This replies outside every middleware, so the security headers are set here.
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error."},
            headers=SECURITY_HEADERS,
        )


def _log_authentication_failure(exc: InvalidCredentialsError | InvalidTokenError) -> None:
    details: dict[str, str | int] = {"reason": exc.reason}
    if exc.user_id is not None:
        details["user_id"] = exc.user_id
    auth_logger.warning("authentication_failed", **details)
