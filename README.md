# NetPulse

NetPulse is a small FastAPI modular monolith for registering network devices and
recording an alert when a device transitions from online to offline. Devices and
alerts are persisted in a local SQLite file (`netpulse.db`, created at startup and
ignored by Git) through SQLAlchemy, so data survives restarts. It does not ping
devices.

## Run

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) for Swagger UI.
The API also provides `GET /devices/summary` and the simulated asynchronous
`GET /devices/{device_id}/probe`. Probe results do not contact real devices or
change device status or alerts.

![NetPulse Swagger UI showing all eight API operations](swagger-ui.png)

To try the alert flow, register an online device, patch it to `offline` twice,
then list alerts. Exactly one alert is recorded for the online-to-offline
transition. Re-registering an existing ID returns HTTP 409. Data stays in
`netpulse.db` across restarts; delete that file to start from an empty database.

Run the async waiting demonstration from the project root:

```bash
python -m examples.async_probe_demo
```

Run the SQLite CRUD demonstration (temporary database, including a delete):

```bash
python -m examples.sqlite_crud_demo
```

## Structured logging and request tracing

Application events are written to stdout as one JSON object per line by
structlog (`app/logging_config.py`), configured once at startup through the
standard `netpulse` logger (INFO by default). Uvicorn's own startup and access
lines stay plain text and its handlers are untouched; add `--no-access-log` to
hide the access lines.

`app/middleware/request_id.py` runs for every HTTP request. It reads
`X-Request-ID` only if it is 1-64 characters of letters, numbers, `_` or `-`;
otherwise it generates `uuid4().hex`. The ID is bound with
`structlog.contextvars`, so every event in that request (route, service,
exception handler, middleware) carries it automatically, and it is returned in
the `X-Request-ID` response header. Nothing passes the ID through function
arguments.

Trace an offline alert with a custom request ID (Swagger UI cannot send custom
headers):

```bash
curl -i -X PATCH "http://127.0.0.1:8000/devices/RTR-401/status" \
  -H "Content-Type: application/json" -H "X-Request-ID: lab-trace-401" \
  -d '{"status":"offline"}'
```

```json
{"device_id": "RTR-401", "previous_status": "online", "new_status": "offline", "event": "device_status_changed", "request_id": "lab-trace-401", "logger": "netpulse.services", "level": "info", "timestamp": "2026-12-04T04:32:30.336287Z"}
{"device_id": "RTR-401", "event": "offline_alert_created", "request_id": "lab-trace-401", "logger": "netpulse.services", "level": "info", "timestamp": "2026-12-04T04:32:30.337443Z"}
{"method": "PATCH", "path": "/devices/{device_id}/status", "status_code": 200, "duration_ms": 21.34, "event": "request_completed", "request_id": "lab-trace-401", "logger": "netpulse.http", "level": "info", "timestamp": "2026-12-04T04:32:30.354769Z"}
```

Events: `device_registration_requested`, `device_registered`,
`device_status_changed` (only when the status really changes),
`offline_alert_created` (once per online-to-offline transition), `domain_error`
(404/409) and `request_completed`. Filter with
`grep lab-trace-401` on the console output.

- **`request_id`** identifies one HTTP request and changes on every request
  (unless the client supplies it); it links all events of that request.
- **`device_id`** identifies a network device and is the same across many
  requests.

Levels: **INFO** for normal business events and request completion;
**WARNING** for handled domain errors (404 unknown device, 409 duplicate), one
per error with `error_type` and `device_id` only; **ERROR** for unexpected
exceptions, logged with exception type and stack trace and then re-raised so
FastAPI returns a 500 (`request_completed` is still emitted once).

Safe logging rules:

- Log event names and safe identifiers (`device_id`, status) only; never request
  bodies, query strings, credentials, connection URLs or raw exception text.
- Never log an unvalidated client header; only validated request IDs are used.
- `redact_sensitive` masks top-level fields named `password`, `token`,
  `api_key`, `authorization` or `secret` (case-insensitive) as `"***"`. It is a
  last-resort safety net, not a substitute for care: it does not inspect nested
  structures, other field names or values, so still avoid logging whole bodies
  and personal data.

Because SQLAlchemy is synchronous, route and service events for database routes
run in FastAPI's thread pool while the middleware runs on the ASGI event loop.
`contextvars` are copied into those worker threads, so the request ID still
reaches them; the trade-off is that database work occupies a pool thread for the
whole request.

## Test

```bash
python -m pytest -q
```

Tests use temporary SQLite databases (the `get_session` dependency is
overridden) and never touch `netpulse.db`.

## Architecture

- **Routes** (`app/routes`) define the HTTP contract and validate requests;
  `app/main.py` maps domain exceptions to HTTP errors.
- **Service** (`app/services`) implements device registration, lookup, and
  status-transition rules without HTTP or storage details.
- **Repository** (`app/repositories`) implements the `DeviceRepository` contract.
  `SQLAlchemyDeviceRepository` is used by the app; `InMemoryDeviceRepository`
  remains as a second implementation of the same contract.
- **Database** (`app/db`) holds the engine, ORM models and the `get_session()`
  unit-of-work dependency: one session per request, committed once on success,
  rolled back on any exception and always closed. Repositories only stage writes,
  so a status change and its alert are saved together or not at all.
- **Events** (`app/events.py`) creates and records offline alerts through the
  repository interface.

The app is one deployable modular monolith: these layers run in one process and
are assembled by the FastAPI application. `app/dependencies.py` builds a
`DeviceService` around a request-scoped repository, so business rules stay in
`DeviceService` and contain no SQLAlchemy code.

FastAPI generates `/openapi.json` from route declarations, response models,
request models, and documented responses; Swagger UI at `/docs` renders that
schema.

## Python runtime: ASGI

Uvicorn is the ASGI server; FastAPI is the ASGI application. ASGI supports async
endpoints such as the simulated probe (`GET /devices/{device_id}/probe`), which
waits without blocking other requests. The older WSGI interface is synchronous
only: one request occupies a worker for its whole duration. Because SQLAlchemy
here is synchronous, the database routes are plain `def` routes (FastAPI runs them
in a thread pool), and the probe's database lookup is run in a thread pool so it
does not block the event loop.
