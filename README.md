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

## Test

```bash
python -m pytest -q
```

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
