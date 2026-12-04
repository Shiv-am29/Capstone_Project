# NetPulse security assessment

Scope: the FastAPI + SQLAlchemy + SQLite backend and the React dashboard in this
repository (Hands-on 1 to 9). The separate `handson_08_django/` project is out of scope.

Every finding is classified as one of:

- **Confirmed issue** - reproduced against the running code, with the evidence listed.
- **Already protected** - a control exists and was checked in the code.
- **Requires review** - not a defect today; a decision or a later check is still needed.

Nothing is listed as an issue unless it was reproduced. This document records the
assessment made **before** Hands-on 9, what was changed, and how each change was verified.

## Baseline (before Hands-on 9)

| Check                      | Result                                                                  |
| -------------------------- | ----------------------------------------------------------------------- |
| Backend tests              | 102 passed (the lab's reference figure is 54; this project has grown)   |
| Frontend lint / build      | clean / successful (35 modules)                                         |
| Database `netpulse.db`     | `integrity_check` ok; 20 devices, 6 alerts; tables `devices`, `alerts`  |
| Backup taken               | `backups/netpulse-<timestamp>.db` (integrity-checked, Git-ignored)      |

Unauthenticated probe of the unmodified API, on a scratch database and with no
credentials at all:

| Operation                           | HTTP |
| ----------------------------------- | ---- |
| `POST /devices`                     | 201  |
| `GET /devices`                      | 200  |
| `GET /devices/summary`              | 200  |
| `GET /devices/{device_id}`          | 200  |
| `GET /devices/{device_id}/probe`    | 200  |
| `PATCH /devices/{device_id}/status` | 200  |
| `GET /alerts`                       | 200  |
| `GET /analytics/devices`            | 200  |
| `GET /health`                       | 200  |

## Summary

| #   | Area                      | Before (Hands-on 7)                                | After Hands-on 9                              |
| --- | ------------------------- | -------------------------------------------------- | --------------------------------------------- |
| 1   | Authentication            | **Confirmed issue** (High)                         | Fixed and verified                            |
| 2   | Authorization             | **Confirmed issue** (High)                         | Fixed and verified                            |
| 3   | Input validation          | **Confirmed issue** (limits); types protected      | Fixed and verified                            |
| 4   | SQL queries               | **Already protected**                              | Still protected; new queries parameterised    |
| 5   | Cross-site scripting      | **Already protected**                              | Still protected in the new UI                 |
| 6   | Error handling            | **Confirmed issue** (422 echo, plain-text 500)     | Fixed and verified                            |
| 7   | Secrets                   | **Confirmed issue** (no `.env` rule); none leaked  | Fixed and verified                            |
| 8   | Logging                   | **Already protected**; extension required review  | Extended and verified                         |
| 9   | CORS                      | **Requires review**                                | Explicit allowlist, verified in a browser     |
| 10  | Security response headers | **Confirmed issue**                                | Fixed and verified                            |

## Findings and resolutions

### 1. Authentication

**Before - confirmed issue.** There was no login. All nine operations answered without
credentials (table above).

**Now.** `POST /auth/login` checks a password against an Argon2id hash and returns an
HS256 JWT valid for 30 minutes. A token must carry `sub`, `iat` and `exp`; the
algorithm is fixed (an `alg: none` or HS512 token is refused); the signature and expiry
are checked; `sub` must be a canonical integer. The user and the **current** role are
read from the database on every request, so a deactivated or deleted user, or a changed
role, takes effect at once, and ids are never reused (`AUTOINCREMENT`) so an old token
cannot open a new account. A malformed stored hash is "no match", never an error, and an
unknown username still costs one Argon2 verification so timing does not reveal accounts.
Every kind of login failure gives the same 401 ("Invalid username or password."), and every
kind of token failure gives the same 401 ("Could not validate credentials."), both with
`WWW-Authenticate: Bearer`.

### 2. Authorization

**Before - confirmed issue.** No roles: the same anonymous caller could register devices
and change their status. `GET /devices/{device_id}/probe` was reviewed for side effects
and is **already protected**: it only awaits a timer and returns a fixed simulated result.

**Now.** Every route except `GET /health` and `POST /auth/login` needs a valid token;
`POST /devices` and `PATCH /devices/{device_id}/status` also need the `admin` role
(403 for a viewer). Protection is applied where each router is included, and a test
fails if any OpenAPI operation outside the two public ones lacks a security requirement.
Authorization is decided before the request body is validated (a viewer posting an
invalid body gets 403, not a 422 that would reveal the rules). The probe stays read-only
and needs a signed-in user.

### 3. Input validation

**Before - types protected, limits a confirmed issue.** Already protected: enums, IPv4,
paging bounds, wrong types (422). Confirmed gaps: a 5,000-character `device_id` and
`name` were accepted (and produced a 5,199-character log line); a `/` in `device_id` made
the device unreachable (`GET /devices/A/B` returned 404); a line break in `name` was stored.

**Now.** `device_id` is 1-64 characters without `/` and without control characters;
`name` is 1-100 characters without control characters; a login `username` is 1-64
characters and a `password` 1-128 (a `SecretStr`, never trimmed, unknown fields refused).
The rules apply to new input only, so devices stored earlier are still returned.
The React form applies the same rules before sending.

### 4. SQL queries

**Before - already protected.** All database access uses SQLAlchemy with bound
parameters; no string-built SQL in `app/`; `search` uses `icontains(..., autoescape=True)`;
the only raw fragment is the constant `literal_column("devices.rowid")`.

**Now - still protected.** The new user queries are SQLAlchemy `select()` statements with
bound parameters, inside the repository. A test keeps `sqlalchemy` out of
`app/services` and `app/routes`.

### 5. Cross-site scripting

**Before - already protected.** React escapes every value it renders; no
`dangerouslySetInnerHTML`, `innerHTML`, `eval`, `localStorage`, `sessionStorage` or
`document.cookie`; the API returns JSON only.

**Now - still protected.** The new sign-in page, header and status buttons render text
only. In a browser run, `localStorage`, `sessionStorage` and cookies were empty after an
Admin sign-in, after a Viewer sign-in, after a 401 forced a sign-out and when the app
called the API directly from either allowed origin, and no token appeared in the DOM or
the URL.

### 6. Error handling

**Before - partly a confirmed issue.** A 422 echoed each submitted value in `input` (for a
login body that fails validation: the submitted password); an unhandled exception returned
plain text. Domain errors (404, 409) were already safe and no stack trace reached clients.

**Now.** A 422 keeps only `loc`, `msg` and `type`. An unexpected error returns
`{"detail": "Internal server error."}` as JSON with the security headers and no stack
trace (the request-ID middleware still logs it once). Login, token and permission
failures have fixed messages. The React app shows fixed messages for network, 5xx and
unexpected responses; only the Add Device form shows the API's field messages.

### 7. Secrets

**Before - confirmed issue, nothing leaked.** `.gitignore` had no `.env` rule. No secret
was present: no `.env`, no tracked secret-like file, no literal credential in tracked source.

**Now.** `.env` and `.env.*` are ignored (`.env.example` is not). `.env.example` holds
`<placeholders>` only. There is **no built-in default signing key**: a missing or
placeholder `JWT_SECRET_KEY` is replaced on first start by a random 86-character key saved
to `.env` with mode `0600`; a key under 32 characters, a bad lifetime or a wildcard origin
stops the app at start-up with a message that never echoes the value. The demo passwords
are read from `.env` by the seed script and never printed, logged or stored in clear.
Tests enforce the ignore rules, the placeholder-only example and that the published
placeholder can never become the signing key.

**An incident worth recording.** During development a real-looking signing key and two
demo passwords were typed into `.env.example`, the only environment file visible at the
time, and that file is tracked. The new guard test failed immediately. The values were
moved to the git-ignored `.env`, the signing key was rotated (it had been displayed in a
tool output) and the placeholders were restored; nothing was committed.

### 8. Logging

**Before - already protected; extension required review.** Structured JSON logs with a
request ID; `redact_sensitive` masked `password`, `token`, `api_key`, `authorization`,
`secret` by exact key name, so names authentication introduces were not covered.

**Now.** The list also covers `access_token`, `refresh_token`, `hashed_password`,
`password_hash`, `jwt_secret_key`, `client_secret`, `cookie` and `set-cookie`. Successful
authentication logs nothing per request. A refused login or token logs one
`authentication_failed` event with a reason code (and the user id when the user is known),
a refused permission logs `authorization_denied`, and a login logs `login_succeeded`.
A test signs in, fails a login in two ways, sends a forged token and attempts a refused write,
and checks that no password, token, hash, `Authorization` value or typed-in username
appears in the output.

### 9. CORS

**Before - requires review.** No CORS middleware (browsers refuse cross-origin reads, the
safe default); the dev server avoided the question with a same-origin proxy.

**Now.** Only the origins in `CORS_ORIGINS` (default `http://localhost:5173` and
`http://127.0.0.1:5173`; `*` and malformed values are refused at start-up), methods
`GET`, `POST`, `PATCH`, headers `Authorization`, `Content-Type`, `X-Request-ID`, no
credentials (the token is a bearer header, not a cookie). Error responses stay readable by
the app. Verified in a real browser: the app worked from both allowed origins calling the
API directly, and a page on another origin was blocked for every request.

### 10. Security response headers

**Before - confirmed issue.** `X-Content-Type-Options`, `X-Frame-Options` and
`Referrer-Policy` were absent.

**Now.** `nosniff`, `DENY` and `strict-origin-when-cross-origin` are added to every
response, including 401, 403, 404, 405, 422, 500 and CORS preflights; login and profile
responses also carry `Cache-Control: no-store`.

## Verification

| Check | Result |
| --- | --- |
| Backend tests | **316 passed** (102 before Hands-on 9; one more test was added later for the demo-device seed script's first run on a new database, which is unrelated to security) with the one existing Starlette/httpx warning |
| Frontend | `npm run lint` clean; `npm run build` succeeds (55 modules after the Tailwind redesign) |
| Database | 20 devices and 6 alerts identical to the baseline (content fingerprint compared), 2 active users, `integrity_check` ok, backup taken before the change |
| Live API, port 8001, real database | both logins 200; no token, invalid token and edited token 401; viewer `POST` and `PATCH` 403; admin passes the role check (an invalid body gives 422 and nothing is written); reads 200 for both roles |
| Admin writes | exercised only on an isolated copy of the database (browser) and in the tests; the live data was never written to |
| Browser (integrated browser, Vite on 5173) | wrong password and unknown user give the same message; Admin and Viewer dashboards and controls; Add Device with client-side and server validation; duplicate 409; status change records an alert; sign-out; refresh requires sign-in; a deactivated user is returned to sign-in on the next request; a demoted admin gets a 403 notice, stays signed in and the controls disappear; sign-out cancels an in-flight request; API down gives a safe message; 390 px layout without horizontal overflow; CORS from `localhost` and `127.0.0.1`; a foreign origin refused |
| After the interface redesign (Tailwind CSS) | The browser app's security behaviour was verified again, with a 99-test headless Chrome suite on the new interface, on the dev server and on the production build: the token is only in memory (never in the page, the URL, storage or a cookie) and is sent only to the API origin; a reload and a sign-out end the session and cancel requests in flight; a 401 returns to sign-in, a 403 keeps the session and removes the controls; text from the server is never shown in the sign-in form, the status button or the data panels; hostile text in API data is rendered as text; a real 60 s token expiry ends the session, also while a dialog is open; direct calls from both allowed origins work and another origin is blocked. The redesign changed only markup and styling: no logic in `apiClient.ts`, the auth provider, the pages' behaviour or the backend |

**Deliberate breakages.** Each control was broken on purpose, one at a time, in a
scratch copy of the project, and the suite was required to fail. All 90 breakages were
detected, for example: allowing every CORS origin, credentials or method; skipping the
signature or expiry check; accepting `alg` other than HS256; accepting an inactive or
deleted user; leaving the admin check out of a route or a router unprotected; dropping a
security header or the generic 401/403/500 bodies; echoing a submitted value in a 422;
logging a password; a built-in fallback key; accepting the `<placeholder>` as a key;
writing a real key into `.env.example`; letting the seed script overwrite a user or store a
plain password. One run exposed a real gap in my tests (nothing asserted that a password
reset leaves the set of accounts alone); it was fixed and the run repeated. Another
survivor was a mistaken mutation of mine (it renamed a constraint instead of removing it)
and was redone properly.

## Requires review before any real deployment

These are known limitations of a local learning setup, not defects:

- **HTTP only.** The app is served over plain HTTP locally. A deployment needs HTTPS (and
  then `Strict-Transport-Security`) and proper secret management.
- **No refresh tokens.** The access token lasts 30 minutes and the browser keeps it in
  memory only, so a page refresh or the expiry means signing in again.
- **No revocation list.** A deactivated user is blocked at once, but a stolen token of an
  active user works until it expires.
- **No MFA and no password-reset flow.** Passwords are set by the operator through the seed
  script (length 12-128 only: no complexity or breached-password check).
- **No rate limiting of login attempts.** Argon2's cost (about 0.13 s per attempt here) is
  the only brake. Production needs throttling or lockout.
- **`/docs` and `/redoc`** load JavaScript from `cdn.jsdelivr.net`; self-host or disable
  them in production.
- **No `Content-Security-Policy`** from the API (it serves JSON; Swagger UI needs inline
  scripts). The static front-end host should set one.
- **First start with several workers.** Each worker would generate a key if none is set;
  set `JWT_SECRET_KEY` yourself when running more than one.
- **Whoever can read `.env` can forge tokens.** It is created `0600` when the app writes
  it; keep that when you create or copy the file.
- **Unparseable JSON** is rejected with 422 by FastAPI before authentication runs; it
  reveals only that the route exists.
