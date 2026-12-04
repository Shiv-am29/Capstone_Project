# NetPulse Django (Capstone Hands-on 8)

An **independent** Django version of the NetPulse network-monitoring scenario. The
folder is self-contained: it has its own virtual environment, dependencies and SQLite
database (`db.sqlite3`). It does not import, call or share anything with the FastAPI
and React NetPulse in the parent folder, and it never opens that project's
`netpulse.db`.

Stack: Python 3.12, Django 6.1, SQLite (Django's default database), Django Admin and
server-rendered Django templates with plain CSS.

What it contains:

- a `Device` model with migrations, managed through **Django Admin** (create, read,
  update and delete);
- a server-rendered **dashboard** (`/`) and **inventory** (`/devices/`) with search and
  filters;
- an idempotent `seed_devices` command that loads 15 demo devices;
- 63 automated tests.

## Quick start

After the [set-up](#set-up-first-time) below:

```bash
python manage.py seed_devices                 # optional: 15 demo devices
python manage.py createsuperuser              # your own admin account (interactive)
python manage.py runserver 127.0.0.1:8085
```

Open <http://127.0.0.1:8085/> for the dashboard and <http://127.0.0.1:8085/admin/> for
Django Admin.

## Set up (first time)

Run these commands in this folder, the one that contains `manage.py`.

**Windows PowerShell**

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
```

If PowerShell says that running scripts is disabled, allow it for the current window
only and activate again: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned`.

**Linux / macOS**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
```

`(.venv)` at the start of the prompt means the environment is active; `deactivate`
leaves it. `requirements.txt` was generated with `python -m pip freeze` after
`python -m pip install django`. `.gitignore` keeps `.venv/`, `db.sqlite3`,
`__pycache__/` and `.env` out of Git: the environment and the database are local, so
every learner builds their own.

## Project versus app

| Part | What it is |
| ---- | ---------- |
| `manage.py` | The command-line entry point: `check`, `migrate`, `runserver`, `test`, `shell` ... |
| `netpulse_django/` | The **project**: configuration for the whole website (`settings.py`, the root `urls.py`, `wsgi.py` / `asgi.py`). |
| `devices/` | An **app**: one feature of the site, with its own model, admin, tests and migrations. |

A project is made of settings plus one or more apps. An app does nothing until it is
listed in `INSTALLED_APPS`; this one is registered as `devices.apps.DevicesConfig`.
The database is Django's default: `db.sqlite3` in this folder, created by `migrate`.

## The Device model

`devices/models.py` defines one table, `devices_device`:

| Field         | Definition                                  |
| ------------- | ------------------------------------------- |
| `device_id`   | `CharField(max_length=20, unique=True)`     |
| `device_name` | `CharField(max_length=100)`                 |
| `device_type` | choices `Router`, `Switch`, `Server`        |
| `ip_address`  | `GenericIPAddressField`                     |
| `status`      | choices `Online`, `Offline`; default `Online` |
| `location`    | `CharField(max_length=100)`                 |
| `created_at`  | `DateTimeField(auto_now_add=True)`          |

`str(device)` is readable, for example `Chennai-Core-Router (NP-DEMO-RTR-001)`. The
choices are stored as the same text you see on screen (`"Router"`, `"Offline"`), and
the model exposes them as `Device.DeviceType.ROUTER` and `Device.Status.ONLINE`.

## Migrations

A migration is a Python file that describes a change to the database; the model is the
source of truth and Django writes the migration from it.

```bash
python manage.py check                          # look for configuration problems
python manage.py makemigrations                 # model -> devices/migrations/0001_initial.py
python manage.py migrate                        # apply migrations to db.sqlite3
python manage.py makemigrations --check --dry-run   # "No changes detected" = model and migrations agree
python manage.py showmigrations devices         # [X] means applied
python manage.py sqlmigrate devices 0001        # the SQL a migration runs
```

Whenever you change `models.py`, run `makemigrations` and then `migrate`.

## Django Admin

`devices/admin.py` registers `Device` with Django's built-in admin:

- the list shows device ID, name, type, IP address, status and location;
- the search box finds a device by ID, name or IP address;
- the filter sidebar narrows the list by device type and status;
- the list is ordered by device ID;
- Add, Change and Delete are Django's default CRUD pages: nothing is custom.

### Create your own administrator

```bash
python manage.py createsuperuser
```

The command is **interactive on purpose**: it asks for a username, an optional e-mail
address and a password (typed twice, and not shown). Django stores only a hash of the
password. Type your own values at the prompts. Do not put a username or password in
a file, a script, an environment variable or Git, and do not run the command with
`--noinput`. The account lives in your local, git-ignored `db.sqlite3`, so each learner
creates their own.

### Start the server

```bash
python manage.py runserver 127.0.0.1:8085
```

Open <http://127.0.0.1:8085/admin/>, sign in, and open **Devices** (the **Add** and
**Change** links). Port 8085 is the verified local development port for this lab; use
it if 8000 or 8001 are taken. Stop the server with `Ctrl+C`.

![Django Admin showing Devices with its Add and Change links](screenshots/01-admin-devices.png)

## Django ORM

The ORM lets Python code read and write the database without hand-written SQL. Open
the shell with `python manage.py shell` (the `Device` model is imported for you). This
is a real session against the 15 demo devices from [`seed_devices`](#demo-data-seed_devices);
the `SQL:` lines are what Django actually ran:

```python
>>> Device.objects.all()
<QuerySet [<Device: Chennai-Core-Router (NP-DEMO-RTR-001)>, <Device: Bengaluru-Edge-Router (NP-DEMO-RTR-002)>, ...(13 more)]>
SQL: SELECT "id", "device_id", "device_name", "device_type", "ip_address", "status", "location", "created_at" FROM "devices_device" LIMIT 21

>>> Device.objects.count()
15
SQL: SELECT COUNT(*) AS "__count" FROM "devices_device"

>>> Device.objects.filter(status="Offline")
<QuerySet [<Device: Coimbatore-Branch-Router (NP-DEMO-RTR-004)>, <Device: Hyderabad-Access-Switch (NP-DEMO-SW-003)>, ...(2 more)]>
SQL: SELECT ... FROM "devices_device" WHERE "status" = 'Offline' LIMIT 21

>>> Device.objects.filter(device_type="Router")        # 5 routers
SQL: SELECT ... FROM "devices_device" WHERE "device_type" = 'Router' LIMIT 21

>>> Device.objects.filter(location="Chennai")          # 3 devices
SQL: SELECT ... FROM "devices_device" WHERE "location" = 'Chennai' LIMIT 21

>>> Device.objects.filter(device_name__icontains="server")   # 5 servers
SQL: SELECT ... FROM "devices_device" WHERE "device_name" LIKE '%server%' ESCAPE '\' LIMIT 21
```

![The ORM session in the Django shell](screenshots/16-orm-shell.png)

(The shell shows a preview, so it adds `LIMIT 21`; the dashboard does not.)

### How the ORM maps to SQL

| ORM | SQL |
| --- | --- |
| `Device.objects` | the table `devices_device` (app name, underscore, model name) |
| `.all()` | `SELECT` every column `FROM` the table |
| `.filter(status="Offline")` | `WHERE "status" = 'Offline'` |
| `.filter(a=1, b=2)` or `.filter(a=1).filter(b=2)` | `WHERE a = 1 AND b = 2` |
| `.filter(Q(a=1) \| Q(b=2))` | `WHERE a = 1 OR b = 2` |
| `device_name__icontains="x"` | `WHERE "device_name" LIKE '%x%'` (case-insensitive substring) |
| `.count()` | `SELECT COUNT(*)` |
| `.values("location").distinct()` | `SELECT DISTINCT "location"` |
| `.order_by("-created_at")` | `ORDER BY "created_at" DESC` |
| `Device.objects.create(...)` | `INSERT INTO` |
| `Device.objects.get_or_create(device_id=..., defaults={...})` | a `SELECT`, then an `INSERT` only if no row matched |

A `QuerySet` is lazy: nothing runs until you loop over it, take its `len()` or print it.
`print(queryset.query)` shows the SQL with the values filled in for readability; Django
sends the values separately as bound parameters, which is what stops user input from
becoming SQL. A new device can be saved with `Device.objects.create(...)` or from the
Admin.

## Dashboard and inventory (Django templates)

The site is rendered on the server with Django views and templates and **plain CSS**:
no React, no REST API, no JavaScript framework.

| URL | Route name | What it shows |
| --- | ---------- | ------------- |
| `/` | `devices:dashboard` | **Device overview**: four summary cards and the inventory |
| `/devices/` | `devices:device_list` | The inventory on its own |
| `/admin/` | `admin:index` | Django Admin (unchanged) |

| File | Role |
| ---- | ---- |
| `netpulse_django/urls.py` | Root routes: `admin/` and everything else in `devices.urls` |
| `devices/urls.py` | The two page routes, with names so nothing hardcodes a path |
| `devices/views.py` | `dashboard` and `device_list`: read the query string, run ORM queries, render a template |
| `devices/forms.py` | `DeviceFilterForm`: validates the `q`, `device_type` and `status` filters |
| `devices/templates/devices/base.html` | The shared layout (sidebar, page header, **Add device** button) |
| `devices/templates/devices/dashboard.html`, `device_list.html` | The two pages; both `{% extends "devices/base.html" %}` |
| `devices/templates/devices/_inventory.html`, `_stat_card.html`, `_icon.html` | Reusable pieces pulled in with `{% include %}` |
| `devices/static/devices/css/netpulse.css` | All styling |

**Template tags used:** `extends` and `block` (inheritance), `for` (table rows), `if` /
`elif` / `else` (empty states), `include` and `with` (partials), `url` (reversing) and
`static`. Output is auto-escaped, so text typed into the search box cannot inject HTML.

### The summary cards

Every number comes from an ORM query when the page is requested; nothing is
hardcoded. `get_dashboard_counts()` in `views.py` runs:

| Card | ORM |
| ---- | --- |
| Total devices | `Device.objects.count()` |
| Online / Offline | `Device.objects.filter(status=Device.Status.ONLINE).count()` (and `OFFLINE`) |
| Locations | `Device.objects.values("location").distinct().count()` |

With an empty database all four cards show `0`.

### The inventory table

Columns: **Device** (name, with the device ID underneath), **Type**, **IP address**,
**Status**, **Location**, **Added** (the creation date) and a link that opens the
device in Django Admin. Newest devices come first. With no devices the table is
replaced by a "No devices yet" message with an **Add device** button and a reminder of
the `seed_devices` command; when filters match nothing a different message offers to
clear them. On narrow screens the sidebar becomes a top bar and each table row turns
into a labelled card.

![The empty dashboard](screenshots/02-dashboard-empty.png)

### Search and filters (GET)

The search box and the two drop-downs form an ordinary `GET` form, so applying a
filter only changes the address, for example `/devices/?q=chennai&status=Offline`:

| Parameter | Effect |
| --------- | ------ |
| `q` | Search text. Every word must appear in the device name, ID, IP address or location (case-insensitive) |
| `device_type` | `Router`, `Switch` or `Server` |
| `status` | `Online` or `Offline` |

Filters combine, and **Clear filters** (shown whenever the address has parameters)
returns to the full list. Only these three parameters are read, and each is validated
by `DeviceFilterForm`: a value that is not a valid choice, or a search longer than
100 characters, is ignored and a notice says so. The summary cards and the sidebar
count always describe the whole inventory. Both pages accept only `GET` and `HEAD`
and never write to the database. Any other method is refused: the view answers
HTTP 405, and Django's CSRF middleware answers HTTP 403 first when the request carries
no valid CSRF token.

### Add Device

The **Add device** button links to the Django Admin "add device" page. The address
comes from `{% url 'admin:devices_device_add' %}`, never from a typed path. Signed
out, the Admin sends you to its login page first and then to the form.

### How a request flows (MTV)

Django's Model-Template-View pattern, for `GET /devices/?q=chennai&status=Offline`:

```text
browser -> URL -> view -> model / ORM -> SQLite -> template -> browser
```

1. **Browser.** It requests `/devices/?q=chennai&status=Offline`.
2. **URL.** Django matches `devices/` against `netpulse_django/urls.py` and then
   `devices/urls.py`, and picks the view named `devices:device_list`.
3. **View.** `device_list` validates the query string with `DeviceFilterForm` and
   builds the queryset with `filter_devices()`.
4. **Model / ORM.** The `Device` model turns that queryset into SQL.
5. **SQLite.** It runs the SQL and returns the matching rows:

   ```sql
   SELECT ... FROM "devices_device"
   WHERE (("device_name" LIKE '%chennai%' ESCAPE '\' OR "device_id" LIKE '%chennai%' ESCAPE '\'
           OR "ip_address" LIKE '%chennai%' ESCAPE '\' OR "location" LIKE '%chennai%' ESCAPE '\')
          AND "status" = 'Offline')
   ORDER BY "created_at" DESC, "id" DESC
   ```

   (`print(queryset.query)` shows the SQL with the values filled in. Django really sends
   them separately as bound parameters, which is what stops user input becoming SQL.)
6. **Template.** The view passes the rows to `device_list.html`, which extends
   `base.html` and loops over them to build the HTML.
7. **Browser.** Django sends the finished HTML back as the response.

### Design

Navy headings, white cards, a pale page background and blue accents, with a sidebar
that becomes a top bar below 1200px wide and table rows that become cards below
920px. Controls have visible focus rings and labels, there is a skip link, and
status is shown as text as well as colour.

## Demo data: `seed_devices`

```bash
python manage.py seed_devices
```

Adds exactly **15 demo devices** through the ORM: 5 routers, 5 switches and 5 servers,
11 online and 4 offline, with one router, one switch and one server in each of five
locations (Chennai, Bengaluru, Hyderabad, Coimbatore and Mumbai). The device IDs start
with `NP-DEMO-` and every address is private (`10.80.1.x` routers, `10.80.2.x` switches,
`10.80.3.x` servers).

| Device ID | Name | Type | IP address | Status | Location |
| --------- | ---- | ---- | ---------- | ------ | -------- |
| `NP-DEMO-RTR-001` | Chennai-Core-Router | Router | 10.80.1.1 | Online | Chennai |
| `NP-DEMO-RTR-002` | Bengaluru-Edge-Router | Router | 10.80.1.2 | Online | Bengaluru |
| `NP-DEMO-RTR-003` | Hyderabad-Branch-Router | Router | 10.80.1.3 | Online | Hyderabad |
| `NP-DEMO-RTR-004` | Coimbatore-Branch-Router | Router | 10.80.1.4 | Offline | Coimbatore |
| `NP-DEMO-RTR-005` | Mumbai-WAN-Router | Router | 10.80.1.5 | Online | Mumbai |
| `NP-DEMO-SW-001` | Chennai-Core-Switch | Switch | 10.80.2.1 | Online | Chennai |
| `NP-DEMO-SW-002` | Bengaluru-Access-Switch | Switch | 10.80.2.2 | Online | Bengaluru |
| `NP-DEMO-SW-003` | Hyderabad-Access-Switch | Switch | 10.80.2.3 | Offline | Hyderabad |
| `NP-DEMO-SW-004` | Coimbatore-Floor-Switch | Switch | 10.80.2.4 | Online | Coimbatore |
| `NP-DEMO-SW-005` | Mumbai-Distribution-Switch | Switch | 10.80.2.5 | Online | Mumbai |
| `NP-DEMO-SRV-001` | Chennai-App-Server | Server | 10.80.3.1 | Online | Chennai |
| `NP-DEMO-SRV-002` | Hyderabad-Web-Server | Server | 10.80.3.2 | Online | Hyderabad |
| `NP-DEMO-SRV-003` | Mumbai-Database-Server | Server | 10.80.3.3 | Offline | Mumbai |
| `NP-DEMO-SRV-004` | Bengaluru-File-Server | Server | 10.80.3.4 | Online | Bengaluru |
| `NP-DEMO-SRV-005` | Coimbatore-Backup-Server | Server | 10.80.3.5 | Offline | Coimbatore |

**It is safe to run again.**

- Each device is looked up with `Device.objects.get_or_create(device_id=..., defaults={...})`
  and is created only when no device has that `device_id`.
- A device that already exists, including one of yours that happens to use a demo ID, is
  left exactly as it is. The command never overwrites, resets or deletes anything.
- All the inserts run in one transaction, so a failure part-way through adds nothing.
- It prints one line per device, then `Created`, `Already existed` and the totals now in
  the database.

| Database | Total | Online | Offline | Locations |
| -------- | ----- | ------ | ------- | --------- |
| Fresh database, after the first run | 15 | 11 | 4 | 5 |
| After a second run (`Created: 0`, `Already existed: 15`) | 15 | 11 | 4 | 5 |
| With devices of your own as well | the actual totals, always counted from the database; one extra online device in a new city gives 16 / 12 / 4 / 6 | | | |

The first run on a fresh database:

```text
$ python manage.py seed_devices
Seeding 15 NetPulse demo devices...
  created   NP-DEMO-RTR-001   Chennai-Core-Router
  created   NP-DEMO-RTR-002   Bengaluru-Edge-Router
  ...
  created   NP-DEMO-SRV-005   Coimbatore-Backup-Server

Created: 15
Already existed: 0
Total devices now: 15 (11 online, 4 offline, 5 locations)
```

and the second run:

```text
$ python manage.py seed_devices
Seeding 15 NetPulse demo devices...
  existing  NP-DEMO-RTR-001   Chennai-Core-Router (left unchanged)
  existing  NP-DEMO-RTR-002   Bengaluru-Edge-Router (left unchanged)
  ...
  existing  NP-DEMO-SRV-005   Coimbatore-Backup-Server (left unchanged)

Created: 0
Already existed: 15
Total devices now: 15 (11 online, 4 offline, 5 locations)
```

![First seed run](screenshots/13-seed-first-run.png)

![Second seed run: nothing inserted](screenshots/14-seed-second-run.png)

Then reload <http://127.0.0.1:8085/>: the dashboard shows **15 total, 11 online, 4
offline and 5 locations**.

![The dashboard after seeding](screenshots/03-dashboard-seeded.png)

## Tests

```bash
python manage.py check
python manage.py test        # everything (63 tests)
python manage.py test devices.tests.SeedDevicesCommandTests   # one class
```

Django creates a separate, temporary test database for every run, so the tests never
read or change `db.sqlite3` or your records. The tests sign in with `force_login()`, so
no credentials are needed. They cover:

- **Model:** defaults, uniqueness, `__str__`, choices and validation.
- **Admin:** registration, ordering, search, filters, add / change / delete and the
  redirect to the login page.
- **Dashboard:** counts on an empty and a populated database, distinct locations, and
  counts that follow the data.
- **Inventory:** the fields shown, newest first, search, filters, combined filters,
  invalid values, escaping, and both empty states.
- **Safety and navigation:** `GET`-only pages that never change the database, the
  **Add device** links, the active sidebar item and the stylesheet.
- **Seed data:** the exact mix of 15 devices and valid private addresses; the first run;
  a second run that changes nothing; your own records and a record that reuses a demo
  ID staying untouched; only missing devices being added; a failure part-way adding
  nothing; and the seeded devices working with the dashboard's and the Admin's search
  and filters (15 / 11 / 4 / 5 on the dashboard).

![check and test output](screenshots/15-check-and-tests.png)

## Limitations

- **No pagination.** The inventory lists every matching device on one page.
- **Read-only dashboard.** Devices are added and edited in Django Admin, which needs
  your own administrator account.
- **Status is recorded, not monitored.** Online and Offline are whatever is stored;
  nothing pings a device.
- **Simple search.** Search is a case-insensitive substring match (SQLite `LIKE`) with
  no ranking, and the location count treats `Chennai` and `chennai` as two locations.
- **Development setup.** `DEBUG` is on, the secret key is the generated development key
  and SQLite is a single local file. Dates are shown in UTC.

## Screenshot checklist

The evidence images are in [`screenshots/`](screenshots/).

| Done | Evidence | File |
| ---- | -------- | ---- |
| [x] | Django Admin: Devices with its Add and Change links | [`01-admin-devices.png`](screenshots/01-admin-devices.png) |
| [x] | Empty dashboard: 0 total, 0 online, 0 offline, 0 locations | [`02-dashboard-empty.png`](screenshots/02-dashboard-empty.png) |
| [x] | Dashboard after seeding: 15 / 11 / 4 / 5 | [`03-dashboard-seeded.png`](screenshots/03-dashboard-seeded.png) |
| [x] | Search for `chennai` (3 of 15) | [`04-search-chennai.png`](screenshots/04-search-chennai.png) |
| [x] | Status filter: Offline (4 of 15) | [`05-filter-status-offline.png`](screenshots/05-filter-status-offline.png) |
| [x] | Type filter: Switch (5 of 15) | [`06-filter-type-switch.png`](screenshots/06-filter-type-switch.png) |
| [x] | Type and status combined on `/devices/` (2 of 15) | [`07-filter-server-offline-devices-page.png`](screenshots/07-filter-server-offline-devices-page.png) |
| [x] | Add device: the Admin form reached from the dashboard's button | [`08-add-device-form.png`](screenshots/08-add-device-form.png) |
| [x] | Dashboard after adding a device: 16 / 12 / 4 / 6 | [`09-dashboard-after-add.png`](screenshots/09-dashboard-after-add.png) |
| [x] | Phone layout | [`10-dashboard-mobile.png`](screenshots/10-dashboard-mobile.png) |
| [x] | Admin device list (ordered by device ID, with search and filters) | [`11-admin-device-list.png`](screenshots/11-admin-device-list.png) |
| [x] | Admin search and filters applied | [`12-admin-search-and-filter.png`](screenshots/12-admin-search-and-filter.png) |
| [x] | First `seed_devices` run | [`13-seed-first-run.png`](screenshots/13-seed-first-run.png) |
| [x] | Second `seed_devices` run (0 inserted) | [`14-seed-second-run.png`](screenshots/14-seed-second-run.png) |
| [x] | `check` and passing `test` | [`15-check-and-tests.png`](screenshots/15-check-and-tests.png) |
| [x] | ORM in the Django shell | [`16-orm-shell.png`](screenshots/16-orm-shell.png) |

The dashboard images show the real `db.sqlite3` (empty, then seeded). The Admin images
(1, 8, 9, 11, 12) and the add-device demonstration were taken on a throw-away copy of
that database with a temporary, password-less session, so that no administrator
account or test device was added to your real database. Capture the same pages after
you create your own superuser.
