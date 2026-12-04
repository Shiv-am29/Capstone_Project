"""HTTP-level tests of authentication, authorization and the secure-coding controls.

Every test runs against a temporary database with its own users; the real netpulse.db
is never touched.
"""

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

import app.services.auth_service as auth_service_module
from app.config import SecuritySettings, get_security_settings
from app.db.models import DeviceRow, UserRow
from app.security import create_access_token, dummy_password_hash

DEVICE = {
    "device_id": "RTR-1",
    "name": "Probe Router",
    "device_type": "router",
    "ip_address": "10.0.0.1",
}
OTHER_DEVICE = {**DEVICE, "device_id": "SW-9", "name": "Probe Switch", "device_type": "switch"}

BAD_LOGIN = {"detail": "Invalid username or password."}
BAD_TOKEN = {"detail": "Could not validate credentials."}
FORBIDDEN = {"detail": "You do not have permission to perform this action."}

SECURITY_HEADERS = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "strict-origin-when-cross-origin",
}
REACT_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]


def login(client: TestClient, username: str, password: str):
    return client.post("/auth/login", json={"username": username, "password": password})


def bearer_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def read_events(text: str) -> list[dict]:
    return [json.loads(line) for line in text.splitlines() if line.startswith("{")]


# --- login -----------------------------------------------------------------------------


def test_login_returns_a_bearer_token_that_opens_the_api(
    anonymous_client: TestClient, make_user: Callable[..., int], demo_password: str
) -> None:
    make_user("alice", "viewer")

    response = login(anonymous_client, "alice", demo_password)

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"access_token", "token_type", "expires_in"}
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 30 * 60
    assert response.headers["cache-control"] == "no-store"
    me = anonymous_client.get("/auth/me", headers=bearer_header(body["access_token"]))
    assert me.status_code == 200
    assert me.json()["username"] == "alice"


def test_login_ignores_username_case_and_padding(
    anonymous_client: TestClient, make_user: Callable[..., int], demo_password: str
) -> None:
    make_user("alice", "viewer")

    assert login(anonymous_client, "  ALICE ", demo_password).status_code == 200


def test_every_login_failure_looks_the_same(
    anonymous_client: TestClient, make_user: Callable[..., int], demo_password: str
) -> None:
    make_user("alice", "viewer")
    make_user("idle", "viewer", is_active=False)

    attempts = {
        "wrong password": login(anonymous_client, "alice", "not-the-right-password"),
        "unknown user": login(anonymous_client, "nobody", demo_password),
        "inactive user, right password": login(anonymous_client, "idle", demo_password),
    }

    for name, response in attempts.items():
        assert response.status_code == 401, name
        assert response.json() == BAD_LOGIN, name
        assert response.headers["www-authenticate"] == "Bearer", name


def test_a_login_for_an_unknown_user_still_costs_one_password_check(
    anonymous_client: TestClient, make_user: Callable[..., int], monkeypatch: pytest.MonkeyPatch
) -> None:
    make_user("alice", "viewer")
    checked: list[str] = []
    real_verify = auth_service_module.verify_password

    def spy(password: str, hashed_password: str) -> bool:
        checked.append(hashed_password)
        return real_verify(password, hashed_password)

    monkeypatch.setattr(auth_service_module, "verify_password", spy)

    login(anonymous_client, "nobody", "whatever-password")
    assert checked == [dummy_password_hash()]  # timing matches a real account

    checked.clear()
    login(anonymous_client, "alice", "whatever-password")
    assert len(checked) == 1 and checked != [dummy_password_hash()]


def test_login_validation_errors_never_echo_what_was_submitted(
    anonymous_client: TestClient,
) -> None:
    too_long = "TooLongPasswordSentinel" * 8  # over the 128 character limit

    response = login(anonymous_client, "alice", too_long)

    assert response.status_code == 422
    assert "TooLongPasswordSentinel" not in response.text
    for error in response.json()["detail"]:
        assert set(error) == {"loc", "msg", "type"}


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"username": "alice"},
        {"password": "x"},
        {"username": "", "password": "x"},
        {"username": "alice", "password": ""},
        {"username": "u" * 65, "password": "x"},
        {"username": "alice", "password": "x", "role": "admin"},  # no extra fields
        {"username": ["alice"], "password": "x"},
    ],
)
def test_login_rejects_malformed_bodies(anonymous_client: TestClient, body: dict) -> None:
    response = anonymous_client.post("/auth/login", json=body)

    assert response.status_code == 422
    assert response.headers["x-content-type-options"] == "nosniff"


def test_login_rejects_a_body_that_is_not_json(anonymous_client: TestClient) -> None:
    response = anonymous_client.post(
        "/auth/login", content=b"username=alice&password=x", headers={"content-type": "text/plain"}
    )

    assert response.status_code == 422
    assert "alice" not in response.text


def test_login_is_post_only(anonymous_client: TestClient) -> None:
    assert anonymous_client.get("/auth/login").status_code == 405


# --- /auth/me and the profile ----------------------------------------------------------


def test_profile_is_safe_and_never_contains_the_password_hash(
    anonymous_client: TestClient,
    make_user: Callable[..., int],
    headers_for: Callable[..., dict[str, str]],
    demo_password_hash: str,
) -> None:
    user_id = make_user("alice", "viewer")

    response = anonymous_client.get("/auth/me", headers=headers_for(user_id))

    assert response.status_code == 200
    profile = response.json()
    assert set(profile) == {"id", "username", "role", "is_active", "created_at"}
    assert profile["id"] == user_id
    assert profile["role"] == "viewer" and profile["is_active"] is True
    assert datetime.fromisoformat(profile["created_at"]).utcoffset() == timedelta(0)
    assert demo_password_hash not in response.text
    assert "argon2" not in response.text
    assert response.headers["cache-control"] == "no-store"


# --- bad credentials: one answer for every kind of failure ------------------------------


@pytest.mark.parametrize(
    "authorization",
    [
        None,
        "",
        "Bearer",
        "Bearer ",
        "Basic YWxpY2U6cGFzc3dvcmQ=",
        "Token abc.def.ghi",
        "Bearer not.a.jwt",
        "Bearer " + "x" * 3000,
    ],
)
def test_missing_or_unusable_credentials_get_the_generic_401(
    anonymous_client: TestClient, authorization: str | None
) -> None:
    headers = {} if authorization is None else {"Authorization": authorization}

    response = anonymous_client.get("/devices", headers=headers)

    assert response.status_code == 401
    assert response.json() == BAD_TOKEN
    assert response.headers["www-authenticate"] == "Bearer"


def forged_tokens(user_id: int) -> dict[str, str]:
    """Tokens that look right but must all be refused."""
    settings = get_security_settings()
    key = settings.jwt_secret_key
    now = datetime.now(UTC)
    fresh = {"sub": str(user_id), "iat": now, "exp": now + timedelta(minutes=5)}
    header, payload, signature = create_access_token(user_id, settings).split(".")
    import base64

    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    claims["sub"] = str(user_id + 1)
    edited = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    return {
        "expired": create_access_token(user_id, settings, now=now - timedelta(minutes=31)),
        "signed with another key": create_access_token(
            user_id, SecuritySettings(jwt_secret_key="x" * 64)
        ),
        "payload edited after signing": f"{header}.{edited}.{signature}",
        "alg none": jwt.encode(fresh, None, algorithm="none"),
        "another algorithm": jwt.encode(fresh, key * 2, algorithm="HS512"),
        "no subject": jwt.encode({k: v for k, v in fresh.items() if k != "sub"}, key, algorithm="HS256"),
        "no expiry": jwt.encode({k: v for k, v in fresh.items() if k != "exp"}, key, algorithm="HS256"),
        "no issue time": jwt.encode({k: v for k, v in fresh.items() if k != "iat"}, key, algorithm="HS256"),
        "numeric subject": jwt.encode({**fresh, "sub": user_id}, key, algorithm="HS256"),
        "issued in the future": create_access_token(user_id, settings, now=now + timedelta(hours=2)),
    }


def test_every_kind_of_bad_token_gets_the_same_401(
    anonymous_client: TestClient,
    make_user: Callable[..., int],
    headers_for: Callable[..., dict[str, str]],
) -> None:
    user_id = make_user("alice", "admin")
    assert anonymous_client.get("/devices", headers=headers_for(user_id)).status_code == 200

    for name, token in forged_tokens(user_id).items():
        response = anonymous_client.get("/devices", headers=bearer_header(token))
        assert response.status_code == 401, name
        assert response.json() == BAD_TOKEN, name  # expired and forged are indistinguishable
        assert response.headers["www-authenticate"] == "Bearer", name


def test_a_token_from_login_expires_after_its_lifetime(
    anonymous_client: TestClient, make_user: Callable[..., int], demo_password: str
) -> None:
    make_user("alice", "admin")
    token = login(anonymous_client, "alice", demo_password).json()["access_token"]
    claims = jwt.decode(token, options={"verify_signature": False})

    assert claims["exp"] - claims["iat"] == 30 * 60
    assert anonymous_client.get("/devices", headers=bearer_header(token)).status_code == 200


# --- the user is checked in the database on every request -------------------------------


def test_a_deleted_users_token_stops_working(
    anonymous_client: TestClient,
    make_user: Callable[..., int],
    headers_for: Callable[..., dict[str, str]],
    session_factory: sessionmaker[Session],
) -> None:
    user_id = make_user("alice", "admin")
    headers = headers_for(user_id)
    assert anonymous_client.get("/devices", headers=headers).status_code == 200

    with session_factory() as session:
        session.delete(session.get(UserRow, user_id))
        session.commit()

    response = anonymous_client.get("/devices", headers=headers)
    assert response.status_code == 401 and response.json() == BAD_TOKEN


def test_a_deactivated_users_token_stops_working(
    anonymous_client: TestClient,
    make_user: Callable[..., int],
    headers_for: Callable[..., dict[str, str]],
    session_factory: sessionmaker[Session],
) -> None:
    user_id = make_user("alice", "admin")
    headers = headers_for(user_id)

    with session_factory() as session:
        session.get(UserRow, user_id).is_active = False
        session.commit()

    response = anonymous_client.get("/devices", headers=headers)
    assert response.status_code == 401 and response.json() == BAD_TOKEN


def test_an_old_token_does_not_open_a_new_account_with_the_same_name(
    anonymous_client: TestClient,
    make_user: Callable[..., int],
    headers_for: Callable[..., dict[str, str]],
    session_factory: sessionmaker[Session],
) -> None:
    old_id = make_user("alice", "admin")
    old_headers = headers_for(old_id)
    with session_factory() as session:
        session.delete(session.get(UserRow, old_id))
        session.commit()

    new_id = make_user("alice", "admin")

    assert new_id != old_id
    assert anonymous_client.get("/devices", headers=old_headers).status_code == 401


def test_a_role_change_applies_to_tokens_already_issued(
    anonymous_client: TestClient,
    make_user: Callable[..., int],
    headers_for: Callable[..., dict[str, str]],
    session_factory: sessionmaker[Session],
) -> None:
    user_id = make_user("alice", "viewer")
    headers = headers_for(user_id)  # one token, used before and after the change
    assert anonymous_client.post("/devices", json=DEVICE, headers=headers).status_code == 403

    def set_role(role: str) -> None:
        with session_factory() as session:
            session.get(UserRow, user_id).role = role
            session.commit()

    set_role("admin")
    assert anonymous_client.post("/devices", json=DEVICE, headers=headers).status_code == 201

    set_role("viewer")
    assert anonymous_client.post("/devices", json=OTHER_DEVICE, headers=headers).status_code == 403


# --- the route matrix ------------------------------------------------------------------

READS = [
    ("GET", "/devices"),
    ("GET", "/devices/summary"),
    ("GET", "/devices/RTR-1"),
    ("GET", "/devices/RTR-1/probe"),
    ("GET", "/alerts"),
    ("GET", "/analytics/devices"),
    ("GET", "/auth/me"),
]
WRITES = [
    ("POST", "/devices", OTHER_DEVICE),
    ("PATCH", "/devices/RTR-1/status", {"status": "offline"}),
]


@pytest.fixture
def seeded(client: TestClient) -> TestClient:
    assert client.post("/devices", json=DEVICE).status_code == 201
    return client


@pytest.mark.parametrize(("method", "path"), READS)
def test_admin_and_viewer_may_read(
    seeded: TestClient, viewer_client: TestClient, method: str, path: str
) -> None:
    assert seeded.request(method, path).status_code == 200
    assert viewer_client.request(method, path).status_code == 200


@pytest.mark.parametrize(("method", "path"), READS)
def test_reads_need_a_token(
    seeded: TestClient, anonymous_client: TestClient, method: str, path: str
) -> None:
    response = anonymous_client.request(method, path)

    assert response.status_code == 401
    assert response.json() == BAD_TOKEN
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize(("method", "path", "body"), WRITES)
def test_writes_are_admin_only(
    seeded: TestClient,
    viewer_client: TestClient,
    anonymous_client: TestClient,
    method: str,
    path: str,
    body: dict,
) -> None:
    assert anonymous_client.request(method, path, json=body).status_code == 401

    forbidden = viewer_client.request(method, path, json=body)
    assert forbidden.status_code == 403
    assert forbidden.json() == FORBIDDEN
    assert "www-authenticate" not in forbidden.headers  # signing in again would not help

    # The refused viewer changed nothing.
    assert [d["device_id"] for d in seeded.get("/devices").json()] == ["RTR-1"]
    assert seeded.get("/devices/RTR-1").json()["status"] == "online"
    assert seeded.get("/alerts").json() == []

    assert seeded.request(method, path, json=body).status_code in (200, 201)


def test_authorization_is_decided_before_the_body_is_validated(
    viewer_client: TestClient, anonymous_client: TestClient
) -> None:
    invalid = {"device_id": "", "name": "", "device_type": "toaster", "ip_address": "x"}

    # A caller who may not write learns nothing about the validation rules.
    assert viewer_client.post("/devices", json=invalid).status_code == 403
    assert anonymous_client.post("/devices", json=invalid).status_code == 401


@pytest.mark.parametrize("path", ["/health", "/docs", "/redoc", "/openapi.json"])
def test_health_and_local_docs_are_public(anonymous_client: TestClient, path: str) -> None:
    assert anonymous_client.get(path).status_code == 200


def test_the_probe_only_reads(
    seeded: TestClient, viewer_client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    before = seeded.get("/devices/RTR-1").json()

    assert viewer_client.get("/devices/RTR-1/probe").json() == {
        "device_id": "RTR-1",
        "reachable": True,
        "simulated": True,
    }

    assert seeded.get("/devices/RTR-1").json() == before
    assert seeded.get("/alerts").json() == []


# --- OpenAPI contract ------------------------------------------------------------------


def operations(spec: dict) -> dict[tuple[str, str], dict]:
    return {
        (method, path): operation
        for path, item in spec["paths"].items()
        for method, operation in item.items()
    }


def test_only_health_and_login_are_open_everything_else_needs_a_token(
    anonymous_client: TestClient,
) -> None:
    spec = anonymous_client.get("/openapi.json").json()

    open_operations = {key for key, op in operations(spec).items() if not op.get("security")}

    # A new route added without authentication shows up here and fails this test.
    assert open_operations == {("get", "/health"), ("post", "/auth/login")}
    assert spec["components"]["securitySchemes"]["HTTPBearer"]["scheme"] == "bearer"


def test_the_two_write_operations_document_the_admin_only_403(
    anonymous_client: TestClient,
) -> None:
    ops = operations(anonymous_client.get("/openapi.json").json())

    with_403 = {key for key, op in ops.items() if "403" in op["responses"]}

    assert with_403 == {("post", "/devices"), ("patch", "/devices/{device_id}/status")}


def test_no_schema_exposes_a_password_hash(anonymous_client: TestClient) -> None:
    spec = anonymous_client.get("/openapi.json").json()
    schemas = spec["components"]["schemas"]

    assert "hashed_password" not in json.dumps(spec)
    assert "password_hash" not in json.dumps(spec)
    assert set(schemas["UserResponse"]["properties"]) == {
        "id", "username", "role", "is_active", "created_at"
    }
    # The only place a password appears is the login request, as a secret input.
    holders = [
        name for name, schema in schemas.items() if "password" in schema.get("properties", {})
    ]
    assert holders == ["LoginRequest"]
    assert schemas["LoginRequest"]["properties"]["password"]["format"] == "password"


# --- response headers ------------------------------------------------------------------


def test_security_headers_are_on_every_kind_of_response(
    anonymous_client: TestClient, viewer_client: TestClient
) -> None:
    responses = {
        "200 health": anonymous_client.get("/health"),
        "200 docs": anonymous_client.get("/docs"),
        "401": anonymous_client.get("/devices"),
        "403": viewer_client.post("/devices", json=DEVICE),
        "404": anonymous_client.get("/no-such-path"),
        "405": anonymous_client.delete("/health"),
        "422": anonymous_client.post("/auth/login", json={}),
        "preflight": anonymous_client.options(
            "/devices",
            headers={"Origin": REACT_ORIGINS[0], "Access-Control-Request-Method": "GET"},
        ),
    }

    for name, response in responses.items():
        for header, value in SECURITY_HEADERS.items():
            assert response.headers.get(header) == value, f"{name}: {header}"


def test_request_ids_are_still_returned(anonymous_client: TestClient) -> None:
    response = anonymous_client.get("/health", headers={"X-Request-ID": "lab-trace-9"})

    assert response.headers["x-request-id"] == "lab-trace-9"


# --- CORS ------------------------------------------------------------------------------


@pytest.mark.parametrize("origin", REACT_ORIGINS)
def test_the_react_app_may_preflight_login_and_authorized_calls(
    anonymous_client: TestClient, origin: str
) -> None:
    response = anonymous_client.options(
        "/auth/login",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization, content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin  # never "*"
    methods = response.headers["access-control-allow-methods"].split(", ")
    assert {"GET", "POST", "PATCH"} <= set(methods)
    assert "DELETE" not in methods and "PUT" not in methods
    allowed = response.headers["access-control-allow-headers"].lower()
    assert "authorization" in allowed and "content-type" in allowed
    assert "access-control-allow-credentials" not in response.headers  # bearer, not cookies


@pytest.mark.parametrize(
    "origin",
    [
        "http://evil.example",
        "https://localhost:5173",
        "http://localhost:3000",
        "http://localhost:5173.evil.example",
        "http://evil.localhost:5173",
        "null",
    ],
)
def test_other_origins_get_no_cors_permission(anonymous_client: TestClient, origin: str) -> None:
    preflight = anonymous_client.options(
        "/devices", headers={"Origin": origin, "Access-Control-Request-Method": "GET"}
    )
    actual = anonymous_client.get("/health", headers={"Origin": origin})

    assert preflight.status_code == 400
    assert "access-control-allow-origin" not in preflight.headers
    assert actual.status_code == 200  # served, but the browser will not expose it
    assert "access-control-allow-origin" not in actual.headers


def test_preflight_refuses_unlisted_methods_and_headers(anonymous_client: TestClient) -> None:
    origin = REACT_ORIGINS[0]

    delete = anonymous_client.options(
        "/devices/RTR-1", headers={"Origin": origin, "Access-Control-Request-Method": "DELETE"}
    )
    custom = anonymous_client.options(
        "/devices",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "x-evil",
        },
    )

    assert delete.status_code == 400
    assert custom.status_code == 400


def test_error_responses_stay_readable_by_the_react_app(anonymous_client: TestClient) -> None:
    response = anonymous_client.get("/devices", headers={"Origin": REACT_ORIGINS[1]})

    assert response.status_code == 401
    assert response.headers["access-control-allow-origin"] == REACT_ORIGINS[1]
    assert "x-request-id" in response.headers["access-control-expose-headers"].lower()


# --- validation of new devices ---------------------------------------------------------


def register(client: TestClient, **overrides: str):
    return client.post("/devices", json={**OTHER_DEVICE, **overrides})


def error_locations(response) -> list[list[str]]:
    return [error["loc"] for error in response.json()["detail"]]


def test_device_id_and_name_have_length_limits(client: TestClient) -> None:
    assert register(client, device_id="D" * 64, name="N" * 100).status_code == 201

    long_id = register(client, device_id="D" * 65)
    long_name = register(client, device_id="OK-2", name="N" * 101)

    assert long_id.status_code == 422
    assert error_locations(long_id) == [["body", "device_id"]]  # one error, not several
    assert long_name.status_code == 422
    assert error_locations(long_name) == [["body", "name"]]


def test_device_id_cannot_contain_a_slash(client: TestClient) -> None:
    response = register(client, device_id="A/B")

    assert response.status_code == 422
    assert error_locations(response) == [["body", "device_id"]]
    assert client.get("/devices").json() == []


@pytest.mark.parametrize("bad", ["a\nb", "a\tb", "a\rb", "a\x00b", "a\x1bb", "a\x7fb"])
def test_control_characters_are_refused_in_ids_and_names(client: TestClient, bad: str) -> None:
    assert register(client, device_id=bad).status_code == 422
    assert register(client, name=bad).status_code == 422
    assert client.get("/devices").json() == []


def test_padding_is_still_trimmed_and_ordinary_unicode_is_allowed(client: TestClient) -> None:
    response = register(client, device_id="  SW-Z1  ", name="Zürich Core 東京")

    assert response.status_code == 201
    assert response.json()["device_id"] == "SW-Z1"
    assert response.json()["name"] == "Zürich Core 東京"


def test_devices_stored_before_the_limits_are_still_returned(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    legacy = DeviceRow(
        device_id="old/" + "x" * 100,
        name="n" * 200,
        device_type="router",
        ip_address="10.9.9.9",
        status="online",
    )
    with session_factory() as session:
        session.add(legacy)
        session.commit()

    response = client.get("/devices")

    assert response.status_code == 200
    assert response.json()[0]["name"] == "n" * 200


def test_validation_errors_never_echo_submitted_values(client: TestClient) -> None:
    response = register(client, ip_address="SUBMITTED-VALUE-SENTINEL")

    assert response.status_code == 422
    assert "SUBMITTED-VALUE-SENTINEL" not in response.text
    for error in response.json()["detail"]:
        assert set(error) == {"loc", "msg", "type"}


# --- error handling --------------------------------------------------------------------


def test_an_unexpected_error_is_generic_json_with_the_security_headers(
    app: FastAPI,
) -> None:
    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("internal-detail-sentinel")

    response = TestClient(app, raise_server_exceptions=False).get("/boom")

    assert response.status_code == 500
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {"detail": "Internal server error."}
    assert "internal-detail-sentinel" not in response.text
    assert "Traceback" not in response.text
    for header, value in SECURITY_HEADERS.items():
        assert response.headers[header] == value


# --- logging ---------------------------------------------------------------------------


def test_authentication_is_logged_without_any_credential(
    anonymous_client: TestClient,
    make_user: Callable[..., int],
    demo_password: str,
    demo_password_hash: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    user_id = make_user("alice", "viewer")
    capsys.readouterr()

    token = login(anonymous_client, "alice", demo_password).json()["access_token"]
    login(anonymous_client, "alice", "WrongPasswordSentinel")
    login(anonymous_client, "TypedPasswordAsUsernameSentinel", "OtherPasswordSentinel")
    anonymous_client.get("/devices", headers=bearer_header("forged.TokenSentinel.value"))
    anonymous_client.post("/devices", json=DEVICE, headers=bearer_header(token))

    out = capsys.readouterr().out
    for secret in (
        demo_password,
        demo_password_hash,
        token,
        "WrongPasswordSentinel",
        "TypedPasswordAsUsernameSentinel",
        "OtherPasswordSentinel",
        "forged.TokenSentinel.value",
        "Bearer",
    ):
        assert secret not in out, secret

    events = [e for e in read_events(out) if e["event"] != "request_completed"]
    assert [e["event"] for e in events] == [
        "login_succeeded",
        "authentication_failed",
        "authentication_failed",
        "authentication_failed",
        "authorization_denied",
    ]
    succeeded, wrong, unknown, forged, denied = events
    assert (succeeded["user_id"], succeeded["role"]) == (user_id, "viewer")
    assert (wrong["reason"], wrong["user_id"]) == ("wrong_password", user_id)
    assert unknown["reason"] == "unknown_user" and "user_id" not in unknown
    assert forged["reason"] == "invalid_token"
    assert (denied["role"], denied["required_role"]) == ("viewer", "admin")


def test_a_signed_in_request_logs_no_authentication_event(
    viewer_client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    capsys.readouterr()

    assert viewer_client.get("/devices").status_code == 200

    assert [e["event"] for e in read_events(capsys.readouterr().out)] == ["request_completed"]


# --- start-up --------------------------------------------------------------------------


def test_start_up_creates_tables_and_resolves_the_security_settings(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.main as main_module

    started: list[str] = []
    monkeypatch.setattr(main_module, "init_db", lambda: started.append("init_db"))
    monkeypatch.setattr(
        main_module, "get_security_settings", lambda: started.append("security settings")
    )

    with TestClient(app):  # running the lifespan; the real netpulse.db is never opened
        pass

    # A missing signing key is generated, and a weak one rejected, before the first request.
    assert started == ["init_db", "security settings"]
