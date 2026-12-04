"""Structured JSON logging for NetPulse application events.

Application events go through structlog into the standard ``netpulse`` logger,
which owns the only handler. Uvicorn's own loggers and handlers are not touched.
"""

import logging
import sys
from typing import Any

import structlog
from structlog.typing import EventDict, WrappedLogger

LOGGER_NAME = "netpulse"
DEFAULT_LEVEL = "INFO"
REDACTED = "***"
SENSITIVE_KEYS = frozenset(
    {
        "password",
        "token",
        "api_key",
        "authorization",
        "secret",
        # Names introduced by authentication.
        "access_token",
        "refresh_token",
        "hashed_password",
        "password_hash",
        "jwt_secret_key",
        "client_secret",
        "cookie",
        "set-cookie",
    }
)

_HANDLER_MARKER = "_netpulse_json_handler"


class _StdoutHandler(logging.StreamHandler):
    """Writes to the current sys.stdout so output capture (pytest) keeps working."""

    def __init__(self) -> None:
        super().__init__(sys.stdout)

    @property
    def stream(self) -> Any:  # type: ignore[override]
        return sys.stdout

    @stream.setter
    def stream(self, value: Any) -> None:
        pass


def redact_sensitive(
    logger: WrappedLogger, method_name: str, event_dict: EventDict
) -> EventDict:
    """Last-resort safety net: mask top-level values of exact sensitive key names.

    It does not inspect nested structures or values; developers must still avoid
    logging whole bodies, personal data and secrets.
    """
    for key in event_dict:
        if key.lower() in SENSITIVE_KEYS:
            event_dict[key] = REDACTED
    return event_dict


def configure_logging(level: str | int = DEFAULT_LEVEL) -> None:
    """Configure logging once; calling it again only updates the level."""
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(level)
    if any(getattr(h, _HANDLER_MARKER, False) for h in logger.handlers):
        return

    shared_processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
    ]
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    handler = _StdoutHandler()
    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=shared_processors,
            processors=[
                structlog.stdlib.ProcessorFormatter.remove_processors_meta,
                structlog.processors.format_exc_info,
                redact_sensitive,
                structlog.processors.JSONRenderer(),
            ],
        )
    )
    setattr(handler, _HANDLER_MARKER, True)
    logger.addHandler(handler)
    # The netpulse handler is the only one: no duplicate lines via the root logger.
    logger.propagate = False
