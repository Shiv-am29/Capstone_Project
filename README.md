# NetPulse

NetPulse is a small FastAPI modular monolith for registering network devices and
recording an alert when a device transitions from online to offline. Devices and
alerts are persisted in a local SQLite file (`netpulse.db`, created at startup and
ignored by Git) through SQLAlchemy, so data survives restarts. It does not ping
devices. A React dashboard (`frontend/`) shows the device inventory from the API.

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

![NetPulse Swagger UI showing all eight API operations, with GET /devices?status=offline expanded](swagger-ui.png)

To try the alert flow, register an online device, patch it to `offline` twice,
then list alerts. Exactly one alert is recorded for the online-to-offline
transition. Re-registering an existing ID returns HTTP 409. Data stays in
`netpulse.db` across restarts; delete that file to start from an empty database.

## Registering devices

`POST /devices` registers a device. All four fields are required; `status` is
optional and defaults to `online`:

| Field         | Rule                                                                      |
| ------------- | ------------------------------------------------------------------------- |
| `device_id`   | text, at least 1 character; chosen by the caller and unique               |
| `name`        | text, at least 1 character                                                |
| `device_type` | `router`, `switch` or `server`                                            |
| `ip_address`  | a valid IPv4 address, for example `192.168.80.10`                         |
| `status`      | `online` (default) or `offline`                                           |

Text is trimmed before it is checked and stored, so a blank or whitespace-only
`device_id` or `name` is rejected. Responses: **201** with the stored device,
**409** `{"detail": "Device 'RTR-106' already exists."}` for a duplicate
`device_id` (also when two requests register the same ID at the same moment, which
the database settles), and **422** with one entry per invalid field. Duplicate names
and IP addresses are allowed. Avoid `/` in a `device_id`: such a device is stored
but cannot be reached through `GET /devices/{device_id}`.

```bash
curl -i -X POST "http://127.0.0.1:8000/devices" -H "Content-Type: application/json" \
  -d '{"device_id":"RTR-106","name":"Chennai-Edge-Router","device_type":"router","ip_address":"192.168.80.10"}'
```

## Filtering and paging devices

`GET /devices` returns a JSON list of devices sorted by `device_id`. All query
parameters are optional and can be combined:

| Parameter     | Meaning                                                                  |
| ------------- | ------------------------------------------------------------------------ |
| `status`      | `online` or `offline`                                                    |
| `device_type` | `router`, `switch` or `server`                                           |
| `search`      | case-insensitive text found in the name, device ID or IP address         |
| `limit`       | page size, 1-100                                                         |
| `offset`      | matching devices to skip (0 or more)                                     |

With neither `limit` nor `offset`, all matches are returned. An `offset` without
a `limit` returns `DEFAULT_PAGE_SIZE` (10, set in `app/config.py`) devices. Values
outside the ranges above (for example `limit=0`, `limit=101`, `offset=-1`) return
HTTP 422. Filtering, sorting and paging run in SQL (`find_devices` in
`SQLAlchemyDeviceRepository`), and `GET /devices/summary` still counts every device.

```bash
curl "http://127.0.0.1:8000/devices?status=offline"
curl "http://127.0.0.1:8000/devices?device_type=router&search=cisco"
curl "http://127.0.0.1:8000/devices?limit=5&offset=5"
```

## Demo data

`scripts/seed_devices.py` adds 15 demo devices (5 routers, 5 switches, 5 servers;
11 online, 4 offline) to `netpulse.db`. Run it from anywhere:

```bash
python scripts/seed_devices.py
```

Devices are registered through `DeviceService`, like `POST /devices`. Because the
API takes a caller-supplied `device_id`, each demo device has a stable ID
(`RTR-601`..`RTR-605`, `SW-601`..`SW-605`, `SRV-601`..`SRV-605`). The script is
safe to repeat: a demo device is skipped when a device with the same name, IP
address or ID already exists, and it reports how many were inserted and skipped.
It never changes or deletes other records. Offline demo devices are created
offline, so (as with `POST /devices`) they raise no alert.

## React dashboard

`frontend/` is a React + TypeScript + Vite app that talks to the API over HTTP.

- **Inventory and summary.** It loads `GET /devices` when the page opens and shows
  Total, Online and Offline device cards above the device inventory table (ID,
  name, type, IP address, status), with loading, empty and error states (and a
  "Try again" button). The cards always count the whole inventory. Device IDs are
  shown exactly as the API returns them, so any string ID works.
- **Add Device.** The button in the header opens a form with the four required
  fields (device ID, name, type, IPv4 address). It checks them before sending
  `POST /devices`, shows a busy state while the request runs, and reports a
  duplicate ID, invalid field values and network or server errors next to the
  fields or in the form. On success the form closes, a confirmation appears, and
  the table and cards reload.
- **Search and filters.** Above the table, a search box (name, ID or IP address)
  and Status and Device Type selects are sent to `GET /devices` as the `search`,
  `status` and `device_type` query parameters, so the backend does the filtering.
  They combine, typing is sent after a short pause, and **Clear Filters** restores
  the full inventory. The count shows "N of M devices" while a filter is active,
  and a message appears when nothing matches. The previous rows stay (dimmed) while
  new results load.

Run FastAPI first (see above), then in a second terminal:

```bash
cd frontend
npm install
npm run build   # type-checks and builds
npm run dev     # http://localhost:5173/
```

The Vite dev and preview servers proxy `/devices` (including `POST` and the query
strings above) to FastAPI at `http://127.0.0.1:8000` (`frontend/vite.config.ts`), so
the browser calls the API on the Vite origin and no CORS configuration is needed. In
development, React StrictMode runs the load effect twice; the first request is
cancelled and the second returns HTTP 200.

![NetPulse React dashboard with Add Device, search and filters](dashboard.png)

![The Add Device form](add-device-form.png)

Pagination controls and status editing are not part of the UI.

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
cd frontend && npm run build && npm run lint
```

Python tests use temporary SQLite databases (the `get_session` dependency is
overridden) and never touch `netpulse.db`. `npm run build` type-checks and builds
the dashboard.

## Architecture

- **Routes** (`app/routes`) define the HTTP contract and validate requests,
  including the `GET /devices` query parameters; `app/main.py` maps domain
  exceptions to HTTP errors.
- **Service** (`app/services`) implements device registration, lookup, listing
  (including the default page size) and status-transition rules without HTTP or
  storage details.
- **Repository** (`app/repositories`) implements the `DeviceRepository` contract.
  `find_devices(DeviceQuery)` filters, sorts and pages devices, and `add_device`
  raises `DuplicateDeviceError` for a taken ID (which the service reports as 409).
  `SQLAlchemyDeviceRepository` is used by the app; `InMemoryDeviceRepository`
  remains as a second implementation of the same contract.
- **Database** (`app/db`) holds the engine, ORM models and the `get_session()`
  unit-of-work dependency: one session per request, committed once on success,
  rolled back on any exception and always closed. Repositories only stage writes,
  so a status change and its alert are saved together or not at all.
- **Events** (`app/events.py`) creates and records offline alerts through the
  repository interface.
- **Config** (`app/config.py`) holds `DEFAULT_PAGE_SIZE` and `MAX_PAGE_SIZE`.
- **Scripts** (`scripts/`) hold operational tools such as `seed_devices.py`.
- **Frontend** (`frontend/`) is the React dashboard; it only talks to the API over
  HTTP.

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
