# NetPulse

NetPulse is a small FastAPI modular monolith for registering network devices and
recording an alert when a device transitions from online to offline. Devices and
alerts are persisted in a local SQLite file (`netpulse.db`, created at startup and
ignored by Git) through SQLAlchemy, so data survives restarts. It does not ping
devices. A React dashboard (`frontend/`) shows the device inventory and SQL analytics from the API.

## Run

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) for Swagger UI.
The API also provides `GET /devices/summary`, the read-only
`GET /analytics/devices` (see [SQL analytics](#sql-analytics)) and the simulated
asynchronous `GET /devices/{device_id}/probe`. Probe results do not contact real
devices or change device status or alerts.

![NetPulse Swagger UI showing all nine API operations, with GET /analytics/devices executed](swagger-ui.png)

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

## SQL analytics

`GET /analytics/devices` is read-only: it runs SELECT statements only, so devices
and alerts never change. The database does the counting, grouping and joining
(`app/repositories/analytics_repository.py`); `AnalyticsService` only arranges the
rows. `router`, `switch` and `server` are always listed (with zeros when there are
none) and any other device type found is appended, so an empty database still gets
a complete answer.

```bash
curl "http://127.0.0.1:8000/analytics/devices"
```

It reads two tables: `devices(device_id, name, device_type, ip_address, status)` and
`alerts(id, device_id, message, timestamp)`. `alerts.device_id` refers to
`devices.device_id`, but the database has no foreign key, so each join is written
out. An alert is created only when an online device goes offline, so a device that
is offline does not necessarily have an alert (`offline_without_alerts` counts
those).

| Field                                | Meaning                                                                     |
| ------------------------------------ | --------------------------------------------------------------------------- |
| `devices.total`, `online`, `offline` | device counts                                                               |
| `devices.by_type`                    | `total`, `online` and `offline` for each device type                        |
| `devices.offline_without_alerts`     | offline devices that have no alert                                          |
| `devices.needing_attention`          | devices that are offline **or** have repeated alerts                        |
| `alerts.total`                       | every alert                                                                 |
| `alerts.per_device`                  | alert count of each device that has alerts, highest first                   |
| `alerts.devices_without_alerts`      | devices that have no alert                                                  |
| `alerts.repeated_devices`            | devices with at least `REPEATED_ALERT_THRESHOLD` (2) alerts                 |
| `alerts.latest`                      | each device's newest alert, newest first, at most `LATEST_ALERT_LIMIT` (5)  |

Each SQL concept shows up in a number in the response, and most of them on the
dashboard. The results below are from the screenshot's data: 20 devices and 6
alerts, four of which are [demo alerts](#demo-alerts).

| SQL concept                          | Query in `analytics_repository.py`                                                                                          | Result on the demo data                                      |
| ------------------------------------ | --------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------ |
| `COUNT` with conditional aggregation | `device_status_totals`: `COUNT(*)` and `COUNT(*) FILTER (WHERE status = 'online')` (needs SQLite 3.30 or newer)             | summary cards: 20 total, 14 online, 6 offline                |
| `GROUP BY`                           | `device_type_status_counts`: one count per `device_type, status`                                                            | one bar per type, e.g. router 4 online and 4 offline         |
| `INNER JOIN`                         | `alert_counts_by_device`: `devices JOIN alerts ON alerts.device_id = devices.device_id` adds the name, drops alert-free devices | `RTR-602` is listed as Branch-Router-02                      |
| `ORDER BY`                           | alert count descending, then `device_id`                                                                                    | `RTR-602` (2 alerts) comes before the one-alert devices      |
| `HAVING`                             | the same query with `HAVING COUNT(alerts.id) >= 2` filters the groups after they are counted                                | Devices with Repeated Alerts: 1 (`RTR-602`)                  |
| `LEFT OUTER JOIN`                    | `devices_without_alerts`: `devices LEFT JOIN alerts ... WHERE alerts.id IS NULL` keeps devices that match no alert         | `alerts.devices_without_alerts`: 15                          |
| `AND`                                | `offline_devices_without_alerts`: `status = 'offline' AND alerts.id IS NULL`                                                | `devices.offline_without_alerts`: 1 (`RTR-605`)              |
| `OR`                                 | `devices_needing_attention`: `status = 'offline' OR device_id IN (repeat offenders)`                                        | `devices.needing_attention`: 6                               |
| Subquery                             | `latest_alert_per_device`: a correlated subquery picks each device's newest alert (by timestamp, then id)                   | the Latest Alerts cards                                      |

`alerts.latest` holds one alert per device (that device's newest) rather than the
newest five alerts overall, so one noisy device cannot hide the others. Alerts whose
device no longer exists are counted in `alerts.total` only.

### Query plans and the index

`python scripts/explain_analytics.py` prints `EXPLAIN QUERY PLAN` for every query
(it opens the database read-only). Without an index, SQLite scans the whole `alerts`
table: once per device for the latest-alert subquery, and with an automatic index
rebuilt on every call for the LEFT JOIN. So `alerts(device_id, timestamp)` is
indexed (`ix_alerts_device_id_timestamp`, declared on `AlertRow`); `init_db` adds it
to an existing database without touching a row, and the plans then show
`SEARCH alerts USING COVERING INDEX ix_alerts_device_id_timestamp (device_id=?)`.
Timings on a scratch copy with 500 devices and 200,000 alerts (they vary by machine):

| Query                                    | Without the index | With the index |
| ---------------------------------------- | ----------------: | -------------: |
| latest alert per device                  |          8,229 ms |         1.0 ms |
| alerts per device (JOIN, GROUP BY)       |            205 ms |          27 ms |
| repeated-alert devices (HAVING)          |            202 ms |          27 ms |
| devices without alerts (LEFT JOIN)       |            237 ms |          15 ms |
| devices needing attention (OR)           |             91 ms |          20 ms |

The device-only queries (totals, counts by type) scan the small `devices` table in
under a millisecond either way, so they get no index.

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

## Demo alerts

NetPulse records an alert only when an online device goes offline, so the demo
devices (and any device registered as offline) have none and the alert analytics
start at zero. `scripts/seed_demo_alerts.py` adds four clearly marked alerts for
devices created by `seed_devices.py`, so the JOIN, GROUP BY, HAVING and latest-alert
results have something to show. `RTR-602` gets two, which makes it the
repeated-alert device:

| Device    | Message                                | Timestamp                 |
| --------- | -------------------------------------- | ------------------------- |
| `RTR-602` | `[DEMO] Uplink interface flapping`     | 90 minutes before the run |
| `SW-603`  | `[DEMO] Port channel degraded`         | 60 minutes before the run |
| `RTR-602` | `[DEMO] High packet loss on WAN link`  | 30 minutes before the run |
| `SRV-603` | `[DEMO] Backup service not responding` | 10 minutes before the run |

```bash
python scripts/seed_demo_alerts.py             # back up, then add the demo alerts
python scripts/seed_demo_alerts.py --dry-run   # show what would change; write nothing
python scripts/seed_demo_alerts.py --cleanup   # back up, then remove only the demo alerts
```

- **Marked and exact.** Every message starts with `[DEMO]`, and only these exact
  (device, message) pairs are ever added or removed, so an alert you made yourself
  is safe, even one that starts with `[DEMO]`.
- **Repeatable.** A pair that already exists is skipped, so a second run adds nothing
  and makes no backup. A device that is not registered is skipped and reported.
- **Backup first.** Before its first write the script copies the database to
  `backups/netpulse-<UTC timestamp>.db` with SQLite's backup API and runs
  `PRAGMA integrity_check` on the copy. `backups/` is ignored by Git.
- **Nothing else changes.** Device rows and all other alerts are never touched, and the
  script never creates a database file or a table. `--cleanup` is the reverse: it
  removes only the four alerts above. Alert ids come from the database, so a
  re-seed after a cleanup gets new ids.
- **Restore.** Stop the API, then run `cp backups/netpulse-<timestamp>.db netpulse.db`.
  This also discards anything saved after the backup was made.

Seeding twice, then cleaning up (run against a copy of the database; the second run
adds nothing and makes no backup):

![seed_demo_alerts.py: dry run, seed, repeated seed, cleanup](seed-demo-alerts.png)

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
- **Analytics.** Below the cards, *Device Analytics* draws a stacked bar per device
  type (green online, red offline; the widths come from the API counts and each bar
  has a text label for screen readers) and *Alert Analytics* shows the total alerts,
  how many devices have repeated alerts, a table of those devices and each device's
  latest alert. Both panels come from one `GET /analytics/devices` request, with
  loading, empty and error states (and "Try again"). They reload after a device is
  registered, and sit side by side on wide screens and stacked on narrow ones.

Run FastAPI first (see above), then in a second terminal:

```bash
cd frontend
npm install
npm run build   # type-checks and builds
npm run dev     # http://localhost:5173/
```

The Vite dev and preview servers proxy `/devices` (including `POST` and the query
strings above) and `/analytics` to FastAPI at `http://127.0.0.1:8000`
(`frontend/vite.config.ts`), so
the browser calls the API on the Vite origin and no CORS configuration is needed. In
development, React StrictMode runs the load effect twice; the first request is
cancelled and the second returns HTTP 200.

![NetPulse React dashboard with device and alert analytics, Add Device, search and filters](dashboard.png)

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
git diff --check
cd frontend && npm run build && npm run lint
```

Python tests use temporary SQLite databases (the `get_session` dependency is
overridden) and never touch `netpulse.db`; the demo-alert tests seed, back up and
clean up temporary databases only. `npm run build` type-checks and builds the
dashboard.

![A passing pytest run and git diff --check](pytest-results.png)

![npm run lint and npm run build](frontend-build.png)

## Source archive

Once the checks above pass and `PRAGMA integrity_check` on `netpulse.db` says `ok`,
commit, tag and pack the tracked sources:

```bash
git add -A
git commit -m "Capstone Hands-on 7: SQL analytics endpoint and React analytics dashboard"
git tag -a handson-07 -m "Capstone Hands-on 7: advanced SQLite analytics"
git archive --format=zip --prefix=NetPulse_HandsOn07/ -o NetPulse_HandsOn07_Source.zip handson-07
unzip -l NetPulse_HandsOn07_Source.zip
```

`git archive` packs only what is committed at the tag, so ignored files such as
`netpulse.db`, `backups/`, `.venv`, `node_modules` and `frontend/dist` never end up
in the archive. `*.zip` is ignored too, so the archive itself is not committed.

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
- **Analytics** (`app/routes/analytics.py`, `app/services/analytics_service.py`,
  `app/repositories/analytics_repository.py`) is a read-only slice of the same
  layers: the repository holds the SQLAlchemy queries, the service shapes the
  response, and the route only serves it.
- **Config** (`app/config.py`) holds `DEFAULT_PAGE_SIZE`, `MAX_PAGE_SIZE`,
  `REPEATED_ALERT_THRESHOLD` and `LATEST_ALERT_LIMIT`.
- **Scripts** (`scripts/`) hold operational tools: `seed_devices.py`,
  `seed_demo_alerts.py` and `explain_analytics.py`.
- **Frontend** (`frontend/`) is the React dashboard; it only talks to the API over
  HTTP.

The app is one deployable modular monolith: these layers run in one process and
are assembled by the FastAPI application. `app/dependencies.py` builds a
`DeviceService` or `AnalyticsService` around a request-scoped repository, so
business rules stay in the services and contain no SQLAlchemy code.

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
