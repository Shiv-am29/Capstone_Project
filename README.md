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
uvicorn app.main:app --reload --port 8001
```

Open [http://127.0.0.1:8001/docs](http://127.0.0.1:8001/docs) for Swagger UI.
`GET /health` and `POST /auth/login` are public; **every other route needs a bearer
token** (see [Authentication and security](#authentication-and-security)). The API also
provides `GET /devices/summary`, the read-only
`GET /analytics/devices` (see [SQL analytics](#sql-analytics)) and the simulated
asynchronous `GET /devices/{device_id}/probe`. Probe results do not contact real
devices or change device status or alerts.

![NetPulse Swagger UI: the eleven operations, locks on the protected ones, Authorize, and the documented 401 and 403 responses](swagger-ui.png)

Sign in once, keep the token in a shell variable and send it with every other call
(create the demo accounts first, see [Demo users](#demo-users)):

```bash
TOKEN=$(curl -s -X POST "http://127.0.0.1:8001/auth/login" -H "Content-Type: application/json" \
  -d "{\"username\":\"admin\",\"password\":\"$DEMO_ADMIN_PASSWORD\"}" | python -c "import json,sys; print(json.load(sys.stdin)['access_token'])")
curl "http://127.0.0.1:8001/devices" -H "Authorization: Bearer $TOKEN"
```

In Swagger UI choose **Authorize**, paste only the `access_token` value and every
locked operation sends it for you. Tokens expire after 30 minutes.

To try the alert flow, sign in as an admin, register an online device, patch it to
`offline` twice, then list alerts. Exactly one alert is recorded for the online-to-offline
transition. Re-registering an existing ID returns HTTP 409. Data stays in
`netpulse.db` across restarts; delete that file to start from an empty database.

## Registering devices

`POST /devices` registers a device and needs an **admin** token. All four fields are
required; `status` is optional and defaults to `online`:

| Field         | Rule                                                                      |
| ------------- | ------------------------------------------------------------------------- |
| `device_id`   | text, 1-64 characters, no `/` and no control characters; chosen by the caller and unique |
| `name`        | text, 1-100 characters, no control characters                             |
| `device_type` | `router`, `switch` or `server`                                            |
| `ip_address`  | a valid IPv4 address, for example `192.168.80.10`                         |
| `status`      | `online` (default) or `offline`                                           |

Text is trimmed before it is checked and stored, so a blank or whitespace-only
`device_id` or `name` is rejected. Responses: **201** with the stored device,
**401** without a valid token, **403** for a viewer, **409**
`{"detail": "Device 'RTR-106' already exists."}` for a duplicate
`device_id` (also when two requests register the same ID at the same moment, which
the database settles), and **422** with one entry per invalid field. Duplicate names
and IP addresses are allowed. The limits and the character rules apply to new input
only: a device stored under older rules is still returned as saved. A `/` is refused
because such a device could not be fetched through `GET /devices/{device_id}`; control
characters (line breaks, tabs, NUL) are refused because they corrupt displays and logs.

```bash
curl -i -X POST "http://127.0.0.1:8001/devices" -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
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
curl "http://127.0.0.1:8001/devices?status=offline" -H "Authorization: Bearer $TOKEN"
curl "http://127.0.0.1:8001/devices?device_type=router&search=cisco" -H "Authorization: Bearer $TOKEN"
curl "http://127.0.0.1:8001/devices?limit=5&offset=5" -H "Authorization: Bearer $TOKEN"
```

## SQL analytics

`GET /analytics/devices` is read-only: it runs SELECT statements only, so devices
and alerts never change. The database does the counting, grouping and joining
(`app/repositories/analytics_repository.py`); `AnalyticsService` only arranges the
rows. `router`, `switch` and `server` are always listed (with zeros when there are
none) and any other device type found is appended, so an empty database still gets
a complete answer.

```bash
curl "http://127.0.0.1:8001/analytics/devices" -H "Authorization: Bearer $TOKEN"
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

`frontend/` is a React + TypeScript + Vite app that talks to the API over HTTP. It opens
on a **sign-in page**; the dashboard (and every request it makes to a protected route)
exists only while someone is signed in.

- **Sign-in.** A responsive dark page: a gradient-bordered card over a navy gradient
  with slowly drifting glows, labelled username and password fields with icons, a
  Show/Hide toggle, a "Signing in…" state and one generic error for
  any failure ("Invalid username or password."). It calls `POST /auth/login`, then
  `GET /auth/me`, and keeps the result in memory (see
  [Sign-in and the in-memory session](#sign-in-and-the-in-memory-session)).
- **Roles.** The header shows the signed-in username, a role badge and **Sign out**.
  An **Admin** sees *Add Device* and a *Mark online/offline* button on every row; a
  **Viewer** sees neither and has read-only access to the inventory, alerts and
  analytics. Hiding a button is a convenience, not security: FastAPI refuses a
  viewer's `POST`/`PATCH` with 403 whatever the page shows.
- **Inventory and summary.** After sign-in it loads `GET /devices` and shows
  Total, Online and Offline device cards above the device inventory table (ID,
  name, type, IP address, status), with loading, empty and error states (and a
  "Try again" button). The cards always count the whole inventory. Device IDs are
  shown exactly as the API returns them, so any string ID works.
- **Add Device (admin).** The button in the header opens a form with the four required
  fields (device ID, name, type, IPv4 address). It checks them before sending
  `POST /devices` (the same rules as the API: an ID of at most 64 characters without
  `/`, a name of at most 100, no control characters), shows a busy state while the
  request runs, and reports a
  duplicate ID, invalid field values and network or server errors next to the
  fields or in the form. On success the form closes, a confirmation appears, and
  the table and cards reload.
- **Change status (admin).** *Mark offline* / *Mark online* on a row calls
  `PATCH /devices/{device_id}/status`. Going online to offline records an alert, so the
  analytics reload with the table. If the API answers 403 (for example the account was
  demoted meanwhile) an error notice appears, the user stays signed in, and the page
  re-reads the role so the controls disappear.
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
npm run lint
npm run dev     # http://localhost:5173/  (or http://127.0.0.1:5173/)
```

The Vite dev and preview servers proxy `/auth`, `/devices` (including `POST`, `PATCH` and
the query strings above) and `/analytics` to FastAPI at `http://127.0.0.1:8001`
(`frontend/vite.config.ts`; set `API_PROXY_TARGET` to use another address), so the
browser calls the API on the Vite origin and needs no CORS permission in development.
The backend nevertheless allows exactly `http://localhost:5173` and
`http://127.0.0.1:5173` (`CORS_ORIGINS`), so the app also works when it calls the API
directly: start Vite with `VITE_API_BASE_URL=http://127.0.0.1:8001 npm run dev` and open
it from either address. `VITE_API_BASE_URL` is a public setting, never a place for a
secret. In
development, React StrictMode runs the load effect twice; the first request is
cancelled and the second returns HTTP 200.

### Look and feel

The interface is dark and gradient-based. It is built with [Tailwind CSS](https://tailwindcss.com)
v4 (through the `@tailwindcss/vite` plugin; there is no hand-written component CSS) and the
[Lucide](https://lucide.dev) icons from `react-icons` (`react-icons/lu`). Both are installed in
`frontend/` only, and only the icons in use reach the bundle.

- **Theme.** `frontend/src/index.css` holds the whole theme: the navy base colours, the
  animations (keyframes declared in `@theme`) and a few base rules. Class names shared by
  several components (buttons, fields, panels) are in `frontend/src/components/ui/styles.ts`,
  next to the small building blocks (`AuroraBackground`, `Panel`, `PanelHeader`,
  `StateMessage`, `Spinner`).
- **Surfaces.** A deep navy gradient with three slowly drifting glows, glass-like panels with
  hairline borders, tinted summary cards, gradient accents and a glowing primary button. The
  glow is decoration: it is hidden from assistive technology, never takes clicks and is
  clipped to the screen, so it cannot cause sideways scrolling.
- **Icons.** Device types, statuses, alerts, roles and actions each have an icon. Every icon
  sits beside a text label (or is the only content of a button that has an accessible name)
  and is hidden from screen readers; `App.tsx` sets that once for all icons through react-icons'
  `IconContext`.
- **Motion.** Cards and panels fade up in a short sequence, table rows fade in, the analytics
  bars grow, the notification and the dialog ease in, and buttons, rows and fields have hover,
  focus and press transitions. Nothing counts up, and every entrance finishes in under a
  second. With `prefers-reduced-motion` every animation and transition finishes at once and
  the glow stops drifting.
- **Readability.** One 2 px cyan focus ring (13:1 against the page) for every control. Muted
  text is `slate-300` or brighter, because the glows behind translucent panels lower the
  contrast of dimmer greys (this was measured on the rendered page, see Verification). The row
  buttons are named "Mark offline *Device name*", so their visible text is the start of their
  accessible name (WCAG 2.5.3, Label in Name). On a phone the table keeps its columns and
  scrolls sideways inside its own focusable region.

### Sign-in and the in-memory session

- **Where the token lives.** `POST /auth/login` returns a JWT. The browser keeps it in a
  variable inside the API client (`frontend/src/apiClient.ts`) and the profile from
  `GET /auth/me` in React state. **Nothing is written to `localStorage`,
  `sessionStorage`, a cookie or the URL**, and the token is never rendered.
- **Why a refresh signs you out.** The page's JavaScript memory is discarded when it
  reloads, so the token is gone and the sign-in form comes back. That is the price of
  not persisting a credential in the browser, where any script running on the page
  could read it (a refresh token or an HttpOnly cookie would be the way to avoid
  re-entering the password; neither is built here).
- **Where the token goes.** `apiRequest` is the only code that calls `fetch`. It adds
  `Authorization: Bearer ...` to protected calls only, sends no credentials or cookies
  (`credentials: 'omit'`), refuses any URL that is not an API path on the configured
  origin, and leaves the sign-in request without a token.
- **Sign out** (or the token expiring after 30 minutes, or the API answering 401)
  clears the token and profile, unmounts the dashboard, so its data disappears, and
  cancels the requests still in flight. A late answer from an earlier session is
  ignored. A 401 returns to the sign-in page with "Your session has ended"; a 403
  shows a permission error and keeps the session.
- **Errors.** Network failures, 5xx responses and unexpected payloads give short, fixed
  messages. The sign-in form, the status button and the data panels never show text
  from the server. Only the Add Device form shows the API's own field messages (a
  duplicate ID, an invalid value), next to the field they belong to.

![The sign-in page](login-screen.png)

![NetPulse React dashboard as an Admin, with device and alert analytics, Add Device, status buttons, search and filters](dashboard.png)

![The same dashboard as a Viewer: read-only, no Add Device and no Actions column](dashboard-viewer.png)

![The dashboard on a 390 px wide phone: the cards and panels stack, and the table scrolls sideways inside its own region](dashboard-mobile.png)

![The Add Device form](add-device-form.png)

Pagination controls are not part of the UI.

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
curl -i -X PATCH "http://127.0.0.1:8001/devices/RTR-401/status" \
  -H "Content-Type: application/json" -H "X-Request-ID: lab-trace-401" \
  -H "Authorization: Bearer $TOKEN" -d '{"status":"offline"}'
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
per error with `error_type` and `device_id` only, and for refused authentication
and authorization (see below); **ERROR** for unexpected
exceptions, logged with exception type and stack trace and then re-raised so
FastAPI returns a 500 (`request_completed` is still emitted once).

Safe logging rules:

- Log event names and safe identifiers (`device_id`, status) only; never request
  bodies, query strings, credentials, connection URLs or raw exception text.
- Never log an unvalidated client header; only validated request IDs are used.
- `redact_sensitive` masks top-level fields named `password`, `token`,
  `api_key`, `authorization`, `secret`, `access_token`, `refresh_token`,
  `hashed_password`, `password_hash`, `jwt_secret_key`, `client_secret`, `cookie` or
  `set-cookie` (case-insensitive) as `"***"`. It is a
  last-resort safety net, not a substitute for care: it does not inspect nested
  structures, other field names or values, so still avoid logging whole bodies
  and personal data.

Because SQLAlchemy is synchronous, route and service events for database routes
run in FastAPI's thread pool while the middleware runs on the ASGI event loop.
`contextvars` are copied into those worker threads, so the request ID still
reaches them; the trade-off is that database work occupies a pool thread for the
whole request.

## Authentication and security

Hands-on 9 adds sign-in and roles to this same FastAPI + React project (the separate
`handson_08_django/` workspace is untouched). Read
[SECURITY_ASSESSMENT.md](SECURITY_ASSESSMENT.md) first: it classifies each security area
as a confirmed issue, already protected or requires review, with the evidence. Missing
authentication is the confirmed gap this step closes.

### Users table and login schemas

`UserRow` (`app/db/models.py`) is the `users` table:

| Column            | Rule                                                                          |
| ----------------- | ----------------------------------------------------------------------------- |
| `id`              | integer primary key; `AUTOINCREMENT`, so a deleted user's id is never reused  |
| `username`        | up to 64 characters, **unique** and indexed (`ix_users_username`), lower case only |
| `hashed_password` | the Argon2 hash; the password itself is never stored                          |
| `role`            | `admin` or `viewer`, enforced by a database `CHECK` constraint                |
| `is_active`       | defaults to true; an inactive user cannot sign in                             |
| `created_at`      | UTC (SQLite stores no time zone, so readers attach UTC again)                 |

The lower-case rule is a second `CHECK`: SQLite compares text case-sensitively, so
without it `Admin` and `admin` would be two look-alike accounts.

`app/schemas.py` holds the request and response bodies of the authentication API:

- `LoginRequest`: `username` (trimmed, lower-cased, 1-64 characters) and `password`
  (a `SecretStr`, 1-128 characters, never trimmed). Unknown fields are rejected.
- `UserResponse`: `id`, `username`, `role`, `is_active`, `created_at`. It has no
  password or hash field, so a hash cannot be serialised by accident.
- `TokenResponse`: `access_token`, `token_type` (`bearer`) and `expires_in` in seconds.

The table is created by the existing `Base.metadata.create_all()` call in `init_db()`:
starting the app (or any script that calls `init_db()`) adds `users` to an existing
`netpulse.db`, never replaces the file, and leaves `devices` and `alerts` untouched.
Back up the database before a schema change:

```bash
python - <<'PY'
from datetime import UTC, datetime
from pathlib import Path
from scripts.seed_demo_alerts import backup_database

print(backup_database(Path("netpulse.db").resolve(), Path("backups"), datetime.now(UTC)))
PY
```

The `users` table starts empty. Accounts are created by the seed script
(see [Demo users](#demo-users)); there is no self-registration endpoint.

### Hashing a password is not signing a token

The two solve different problems (`app/security.py`):

| | Password hashing | Token signing |
| --- | --- | --- |
| Protects | a **stored** secret | a **claim in transit** |
| Algorithm | Argon2id (salted, memory-hard, deliberately slow) | HMAC-SHA256 (HS256) with a server secret |
| Reversible? | No: only "does this password match?" can be asked | The payload is readable by anyone; only *tampering* is detectable |
| Used | once, at login | on every request afterwards |
| If leaked | an attacker still has to guess each password slowly | an attacker who knows the **key** can forge tokens |

`POST /auth/login` checks the password against the Argon2 hash and, if it matches,
returns a JWT that says "user 7, issued at *t*, expires at *t*+30 min". The token holds
only `sub` (user id), `iat` and `exp`: **not the role and no secret**. The server
verifies the signature, the fixed algorithm (`HS256`; `alg: none` and other
algorithms are refused) and the expiry, then looks the user up in the database on every
request. A deactivated or deleted user, or a changed role, therefore takes effect
immediately instead of when the token expires. Deleted users' ids are never reused
(`AUTOINCREMENT`), so an old token cannot open a newer account.

### Roles and the route matrix

| Operation | No valid token | Viewer | Admin |
| --- | --- | --- | --- |
| `GET /health`, `POST /auth/login`, `/docs`, `/redoc`, `/openapi.json` | open | open | open |
| `GET /auth/me` | 401 | 200 | 200 |
| `GET /devices`, `/devices/summary`, `/devices/{device_id}`, `/devices/{device_id}/probe`, `/alerts`, `/analytics/devices` | 401 | 200 | 200 |
| `POST /devices` (register) | 401 | **403** | 201 |
| `PATCH /devices/{device_id}/status` | 401 | **403** | 200 |

- **401** `{"detail": "Could not validate credentials."}` with `WWW-Authenticate: Bearer`,
  for a missing, malformed, expired, forged or revoked token. All of those give the
  same answer, so a caller cannot tell them apart. A failed login is also 401 with
  `{"detail": "Invalid username or password."}`, identical for an unknown user, a wrong
  password and an inactive account.
- **403** `{"detail": "You do not have permission to perform this action."}`: the token is
  fine but the role is not enough. Signing in again would not help, so there is no
  `WWW-Authenticate` header.
- Authorization is decided **before** the request body is validated, so a viewer who
  posts an invalid body gets 403, not a 422 that would reveal the validation rules.
  (A body that is not even parseable JSON is rejected with 422 first, by FastAPI.)
- Protection is applied where the routers are included in `app/main.py`; `/health` and
  the login route sit in their own public routers. A test fails if any OpenAPI
  operation other than `GET /health` and `POST /auth/login` lacks a security requirement.
- `GET /devices/{device_id}/probe` was reviewed for side effects: it only waits and
  returns a simulated result, so any signed-in user may call it.

### Configuration and secrets

Settings come from the process environment, then from the git-ignored `.env`
(`.env.example` lists the names with `<placeholders>`; it is tracked, so it must never
hold a real value):

| Variable | Meaning |
| --- | --- |
| `JWT_SECRET_KEY` | signing key, at least 32 characters |
| `JWT_EXPIRE_MINUTES` | token lifetime, 1-1440, default 30 |
| `CORS_ORIGINS` | allowed browser origins, default `http://localhost:5173,http://127.0.0.1:5173` |
| `DEMO_ADMIN_PASSWORD`, `DEMO_VIEWER_PASSWORD` | seed-script passwords, see [Demo users](#demo-users) |

There is **no built-in default key**. If `JWT_SECRET_KEY` is missing (or is still the
`<placeholder>` from `.env.example`), the first start generates a random 86-character
key and saves it to `.env` with owner-only permissions (`0600`). A key shorter than 32
characters, a malformed `JWT_EXPIRE_MINUTES` or a `*` / malformed origin stops the app
at start-up with a clear message that never echoes the value. When more than one worker
is started for the first time, set `JWT_SECRET_KEY` yourself so they share one key.
Changing the key signs everyone out.

### Secure-coding controls

| Area | Control |
| --- | --- |
| Passwords | Argon2id hashes only; a malformed stored hash is "no match", never an error; unknown usernames are verified against a dummy hash so timing does not reveal them |
| Tokens | HS256 only; `sub`, `iat`, `exp` required; signature and expiry checked; `sub` must be a canonical integer |
| SQL | parameterised SQLAlchemy only; `search` is escaped (`autoescape=True`) |
| Input | `device_id` 1-64 characters without `/`; `name` 1-100 characters; no control characters; login `username` 1-64, `password` 1-128 |
| Errors | 422 bodies keep only `loc`, `msg` and `type`: the submitted value (a password, say) is never echoed; an unexpected error is `{"detail": "Internal server error."}` with no stack trace |
| Logging | one `authentication_failed` (with a reason code), `authorization_denied` or `login_succeeded` event; never a password, token, hash, `Authorization` header or the username typed in a failed login |
| Headers | every response, errors and preflights included, carries `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`; login and profile responses add `Cache-Control: no-store` |
| CORS | only the configured origins (never `*`), methods `GET`, `POST`, `PATCH`, headers `Authorization`, `Content-Type`, `X-Request-ID`, no cookies or credentials |
| XSS | React escapes all rendered text; no `dangerouslySetInnerHTML`, `innerHTML` or `eval`; no token in `localStorage`, `sessionStorage` or cookies |
| Secrets | `.env` is git-ignored; `.env.example` has placeholders only (a test enforces both) |

### Known limitations

This is a local learning setup, not a production deployment:

- Plain **HTTP** on localhost. A real deployment needs HTTPS (and then HSTS) and proper
  secret management.
- No refresh tokens: after 30 minutes you sign in again. No token revocation list (a
  deactivated user is blocked at once, but a stolen token of an active user works until
  it expires), no MFA, no password-reset flow, and **no rate limiting** of login attempts
  (Argon2's cost is the only brake).
- `/docs` and `/redoc` load their JavaScript from `cdn.jsdelivr.net`: self-host or
  disable them in production.
- No `Content-Security-Policy` is set by the API (it serves JSON; Swagger UI needs inline
  scripts).

### Demo users

`scripts/seed_users.py` creates the two demo accounts, an **admin** (role `admin`) and a
**viewer** (role `viewer`). Their passwords are not in the code, on the command line or
in Git: choose them yourself in the git-ignored `.env` (copy `.env.example` to `.env`
first; keep them out of chat, commits and screenshots):

```
DEMO_ADMIN_PASSWORD=<12-128 characters>
DEMO_VIEWER_PASSWORD=<a different password, 12-128 characters>
```

```bash
python -m scripts.seed_users                    # first run inserts both accounts
python -m scripts.seed_users                    # second run skips both: nothing changes
python -m scripts.seed_users --reset-passwords  # deliberately replace the stored hashes
```

- The passwords are read from the environment or `.env` and checked **before** the
  database is touched: a missing or `<placeholder>` value, a length outside 12-128, or
  the same password for both accounts stops the script with a message that names the
  variable but never its value.
- Only missing users are inserted. An existing user is skipped and left exactly as it is
  (the report says what it found, for example "already exists as viewer, inactive").
  `--reset-passwords` replaces only the password hash of existing demo users; roles and
  the active flag are never changed.
- The report lists usernames, roles and what happened. It never prints a password or a
  hash. `--database PATH` seeds another SQLite file (the default is the project's
  `netpulse.db`), and `users` is created by `init_db()` if it is missing; devices and
  alerts are not touched.

![python -m scripts.seed_users run twice, then the users without hashes](seed-users.png)

To check the roles from a terminal, keep the token in a shell variable (never paste it
into chat or a screenshot):

```bash
API=http://127.0.0.1:8001
login() { curl -s -X POST $API/auth/login -H "Content-Type: application/json" \
  -d "{\"username\":\"$1\",\"password\":\"$2\"}" | python -c "import json,sys; print(json.load(sys.stdin)['access_token'])"; }
VIEWER_TOKEN=$(login viewer "$DEMO_VIEWER_PASSWORD")
curl -i $API/devices                                                     # 401: no token
curl -i $API/devices -H "Authorization: Bearer not.a.valid.token"        # 401: invalid token
curl -i -X POST $API/devices -H "Authorization: Bearer $VIEWER_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"device_id":"RTR-999","name":"Nope","device_type":"router","ip_address":"10.9.9.9"}'   # 403
```

![Live API: public health, both logins, 401 and 403 responses](auth-401-403.png)

### Verification

| Check | Result |
| --- | --- |
| Backend tests | `python -m pytest -q`: **316 passed** (315 at the end of Hands-on 9, plus the first-run regression test described under Test); the one warning is the existing Starlette/httpx deprecation |
| Frontend | `npm run lint` clean, `npm run build` succeeds (55 modules; about 83 kB of JavaScript and 9 kB of CSS, gzipped) |
| Live API (port 8001, real `netpulse.db`) | both logins 200; no, invalid and tampered token 401; viewer `POST` and `PATCH` 403; reads 200 for both roles |
| Admin writes | 201 / 200 only against an isolated copy of the database and in the tests; the live data was not written to |
| Database | 20 devices and 6 alerts exactly as before (content fingerprint compared), 2 active users, `PRAGMA integrity_check` ok |
| Browser | sign-in, wrong password, Admin and Viewer dashboards, role controls, Add Device, status change, sign-out, refresh requires sign-in, 401 and 403 handling, request cancellation on sign-out and a 390 px layout were exercised; CORS from `localhost` and `127.0.0.1` on port 5173, and a foreign origin refused |
| End to end: API | 194 checks over real HTTP against a scratch copy of the database (sign-in, the role matrix, filters and paging, validation, special-character IDs, status changes and alerts, analytics compared with independent SQL, headers, CORS, concurrency), 6 more after a server restart, 16 for a real (not mocked) token expiry, and a 22-point audit of the JSON log (valid JSON, request IDs, route templates, and no password, hash, key or token anywhere) |
| End to end: scripts and fresh install | 56 checks of the seed and explain scripts and the examples in a scratch copy of the project, and 40 on a clean install (key generation with owner-only permissions, reuse across restarts, a `<placeholder>` key replaced, bad settings refused at start-up, a read-only checkout, custom CORS origins). `netpulse.db`, `.env` and `backups/` were fingerprinted before and after and did not change |
| End to end: browser | 99 tests in headless Chrome, run against both `vite dev` and the production build (`vite preview`): sign-in, both roles, filters and the stale-response race, Add Device with every failure mode, special-character IDs, status changes, a deactivated or demoted account, session and storage rules, API trouble and hostile data, keyboard and focus, axe-core (WCAG 2.2 AA and best practices) in 9 states with no findings, text contrast measured on the rendered pixels in 7 states, layouts from 320 to 1920 px and reduced motion. Also a real 60 s token expiry (idle, with a dialog open, and found by the next request) and the app calling the API directly from both allowed origins, with a foreign origin blocked |

The end-to-end scripts ran in a throw-away environment outside the repository (a copy of the
data, throw-away passwords and a scratch signing key, on other ports), so they are not part of
the project. They found one defect, the `seed_devices.py` first-run failure described under
Test, which is fixed.

Each security control was also verified by breaking it on purpose and confirming a test
fails; the results are in [SECURITY_ASSESSMENT.md](SECURITY_ASSESSMENT.md).

## Test

```bash
python -m pytest -q
git diff --check
cd frontend && npm run build && npm run lint
```

Python tests use temporary SQLite databases (the `get_session` dependency is
overridden) and never touch `netpulse.db`; the demo-alert tests seed, back up and
clean up temporary databases only. `tests/conftest.py` fixes the signing key and other
settings in the environment before the app is imported, so tests never read or write
the real `.env`. The default `client` fixture is signed in as an admin so the earlier
tests keep their assertions; use `viewer_client` or `anonymous_client` for 403 and 401
cases. `npm run build` type-checks and builds the dashboard.

Test files added or extended in Hands-on 9: `test_user_model.py` and
`test_auth_schemas.py` (the table and the safe schemas), `test_security.py` (Argon2 and
JWT), `test_config.py` (secrets, `.env`, CORS origins), `test_user_repository.py`,
`test_auth_api.py` (login, bad and forged tokens, deleted and deactivated users, role
changes, the route matrix, OpenAPI security, headers, CORS, validation, error bodies,
log redaction, start-up) and `test_seed_users.py` (the seed script and idempotency).

`tests/test_seed_devices.py` also runs the script's `main()` against a brand-new database,
the first run of a fresh install. The other tests start from a database that already has its
tables, so they never did, and on a new database `python scripts/seed_devices.py` stopped
with `MultipleResultsFound` (SQLAlchemy's check for the tables that do not exist yet also
consults SQLite's `temp` schema, so the connection then lists two databases, not one) and
seeded nothing until it was run a second time. It now picks the main database file.

![A passing pytest run and git diff --check](pytest-results.png)

![npm run lint and npm run build](frontend-build.png)

![End-to-end results: API, scripts, fresh install, browser, expiry and direct CORS](e2e-results.png)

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
  including the `GET /devices` query parameters; `app/error_handlers.py` maps domain,
  authentication and validation errors to HTTP responses. `health.py` and `auth.py` are
  the public routers; `app/main.py` adds the sign-in requirement to every other router.
- **Service** (`app/services`) implements device registration, lookup, listing
  (including the default page size) and status-transition rules without HTTP or
  storage details. `auth_service.py` holds the login and token rules.
- **Security** (`app/security.py`, `app/auth.py`) hashes passwords with Argon2, signs and
  verifies the JWTs, and provides the `get_current_user` and `require_admin`
  dependencies. `app/middleware/security_headers.py` adds the response headers.
- **Repository** (`app/repositories`) implements the `DeviceRepository` contract.
  `find_devices(DeviceQuery)` filters, sorts and pages devices, and `add_device`
  raises `DuplicateDeviceError` for a taken ID (which the service reports as 409).
  `SQLAlchemyDeviceRepository` is used by the app; `InMemoryDeviceRepository`
  remains as a second implementation of the same contract. `SQLAlchemyUserRepository`
  implements `UserRepository` and is the only place that touches the `users` table.
- **Database** (`app/db`) holds the engine, ORM models (`DeviceRow`, `AlertRow`,
  `UserRow`) and the `get_session()`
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
  `REPEATED_ALERT_THRESHOLD`, `LATEST_ALERT_LIMIT`, the device ID and name limits and the
  security settings (signing key, token lifetime, CORS origins) read from the environment
  and `.env`.
- **Scripts** (`scripts/`) hold operational tools: `seed_devices.py`,
  `seed_demo_alerts.py`, `seed_users.py` and `explain_analytics.py`.
- **Frontend** (`frontend/`) is the React dashboard, styled with Tailwind CSS and
  react-icons; it only talks to the API over
  HTTP, through one API client that holds the in-memory token.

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
