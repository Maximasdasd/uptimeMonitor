import asyncio
from secrets import token_urlsafe
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient

from uptimemonitor.core.config import settings
from uptimemonitor.db.database import get_async_session
from uptimemonitor.dependencies.users import get_current_user
from uptimemonitor.main import app

pytestmark = pytest.mark.anyio


@pytest.fixture
async def http(monkeypatch):
    async def no_database():
        # Этим сценариям достаточно проверки запроса до обращения к БД.
        yield None

    origin = "https://test.example"
    monkeypatch.setitem(app.dependency_overrides, get_async_session, no_database)
    monkeypatch.setattr(settings, "allowed_origins", (origin,))
    # При 500 и 503 Starlette после отправки ответа повторно поднимает исключение.
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url=origin) as client:
        yield client


def check_error(response, status, code):
    assert response.status_code == status
    body = response.json()
    assert body["error"]["code"] == code
    assert body["error"]["message"]
    assert "details" in body["error"]
    assert response.headers.get_list("X-Request-ID") == [body["request_id"]]
    assert UUID(body["request_id"]).version == 4


async def test_parallel_requests_have_distinct_ids(http):
    health, me, missing, method = await asyncio.gather(
        http.get("/health"),
        http.get("/api/v1/me"),
        http.get("/missing"),
        http.get("/api/v1/auth/login"),
    )
    assert health.status_code == 200
    check_error(me, 401, "authentication_required")
    check_error(missing, 404, "resource_not_found")
    check_error(method, 405, "method_not_allowed")
    assert "POST" in method.headers["Allow"]
    assert len({r.headers["X-Request-ID"] for r in (health, me, missing, method)}) == 4


@pytest.mark.parametrize("operation", ["register", "login", "logout"])
@pytest.mark.parametrize("origin", [None, "https://other.example"])
async def test_origin_required(http, operation, origin):
    headers = {"Origin": origin} if origin else {}
    response = await http.post(f"/api/v1/auth/{operation}", headers=headers, json={})
    check_error(response, 403, "invalid_origin")


async def test_validation_hides_input(http):
    password = token_urlsafe(100)
    response = await http.post(
        "/api/v1/auth/register",
        headers={"Origin": "https://test.example"},
        json={"username": "tester", "email": "tester@example.org", "password": password},
    )
    check_error(response, 422, "validation_error")
    assert response.json()["error"]["details"][0]["field"] == "password"
    assert password not in response.text


@pytest.mark.parametrize(
    "exception, status, code",
    [
        (RuntimeError, 500, "internal_server_error"),
        (ConnectionRefusedError, 503, "service_unavailable"),
    ],
)
async def test_server_errors_keep_request_id(http, monkeypatch, exception, status, code):
    async def unavailable():
        raise exception("internal diagnostics")

    monkeypatch.setitem(app.dependency_overrides, get_current_user, unavailable)
    response = await http.get("/api/v1/me")
    check_error(response, status, code)
    assert "internal diagnostics" not in response.text
