# NetPulse

NetPulse is a small FastAPI modular monolith for registering network devices and
recording an alert when a device transitions from online to offline. It uses
in-memory storage only; data resets when the process restarts, and it does not
ping devices.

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
transition. Re-registering an existing ID returns HTTP 409. Device and alert
data are held in memory and reset when the application process restarts.

Run the async waiting demonstration from the project root:

```bash
python -m examples.async_probe_demo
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
- **Repository** (`app/repositories`) owns the in-memory device dictionary and
  alert list, returning copies to protect stored state.
- **Events** (`app/events.py`) creates and records offline alerts through the
  repository interface.

The app is one deployable modular monolith: these layers run in one process and
are assembled by the FastAPI application. A future database-backed repository
can implement the same repository operations and be passed to the service,
leaving business rules in `DeviceService`.

FastAPI generates `/openapi.json` from route declarations, response models,
request models, and documented responses; Swagger UI at `/docs` renders that
schema.
