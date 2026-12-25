import asyncio
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from http.cookies import SimpleCookie
from secrets import token_urlsafe

import pytest
from sqlalchemy import func, select, update

from uptimemonitor.models import User, UserSession
from uptimemonitor.repositories.session import SessionRepository
from uptimemonitor.repositories.users import UserRepository

pytestmark = pytest.mark.anyio
REGISTER = "/api/v1/auth/register"
LOGIN = "/api/v1/auth/login"
LOGOUT = "/api/v1/auth/logout"
ME = "/api/v1/me"


async def login(client, account, field="username"):
    data = {"login": account[field], "password": account["password"]}
    response = await client.post(LOGIN, json=data)
    assert response.status_code == 200
    return response


async def test_register_normalizes_email_and_rejects_duplicates(client):
    data = {"username": "tester", "email": " Tester@Example.org ", "password": token_urlsafe(24)}
    response = await client.post(REGISTER, json=data)
    assert response.status_code == 201
    assert response.json()["email"] == "tester@example.org"
    assert "password" not in response.json()
    assert "password_hash" not in response.json()

    duplicate = await client.post(
        REGISTER, json={**data, "username": "other", "email": "tester@example.org"}
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "email_already_exists"
    duplicate = await client.post(REGISTER, json={**data, "email": "other@example.org"})
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "username_already_exists"


@pytest.mark.parametrize("field", ["email", "username"])
async def test_concurrent_registration(client, sessions, monkeypatch, field):
    # Оба запроса проходят предварительные SELECT до первой вставки.
    barrier = asyncio.Barrier(2)
    register = UserRepository.register

    async def synchronized_register(self, *args, **kwargs):
        await asyncio.wait_for(barrier.wait(), timeout=10)
        return await register(self, *args, **kwargs)

    monkeypatch.setattr(UserRepository, "register", synchronized_register)
    first = {"username": "first", "email": "first@example.org", "password": token_urlsafe(24)}
    second = {"username": "second", "email": "second@example.org", "password": token_urlsafe(24)}
    second[field] = first[field]
    responses = await asyncio.gather(
        client.post(REGISTER, json=first),
        client.post(REGISTER, json=second),
    )
    assert sorted(response.status_code for response in responses) == [201, 409]
    conflict = next(response for response in responses if response.status_code == 409)
    assert conflict.json()["error"]["code"] == f"{field}_already_exists"
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(User)) == 1


async def test_unknown_user_and_wrong_password_have_same_error(client, account):
    errors = []
    for name in (account["username"], "unknown"):
        response = await client.post(LOGIN, json={"login": name, "password": "wrong"})
        assert response.status_code == 401
        errors.append(response.json()["error"])
    assert errors[0] == errors[1]


async def test_session_cookie_storage_and_me(client, account, sessions):
    before = datetime.now(UTC)
    response = await login(client, {**account, "email": " TESTER@EXAMPLE.ORG "}, "email")
    after = datetime.now(UTC)
    cookie = SimpleCookie(response.headers["set-cookie"])["session_token"]
    assert cookie["secure"] and cookie["httponly"]
    assert cookie["samesite"].lower() == "lax"
    assert cookie["path"] == "/" and not cookie["domain"]
    digest = sha256(cookie.value.encode()).hexdigest()
    assert cookie.value not in response.text
    assert cookie.value != response.json()["csrf_token"]

    async with sessions() as db:
        stored = (await db.scalars(select(UserSession))).one()
        assert stored.token_hash == digest
        assert before + timedelta(hours=12) <= stored.expires_at <= after + timedelta(hours=12)

    me = await client.get(ME)
    assert me.status_code == 200
    assert me.json()["user"] == response.json()["user"]
    assert me.json()["csrf_token"] == response.json()["csrf_token"]
    assert cookie.value not in me.text
    async with sessions() as db:
        assert await db.scalar(select(UserSession.expires_at)) == stored.expires_at


async def test_session_expires_at_exact_boundary(client, account, sessions):
    await login(client, account)
    async with sessions.begin() as db:
        # PostgreSQL now() одинаков для обоих запросов в одной транзакции.
        await db.execute(update(UserSession).values(expires_at=func.now()))
        digest = await db.scalar(select(UserSession.token_hash))
        assert await SessionRepository(db).get_active_by_token_hash(digest) is None

    assert (await client.get(ME)).status_code == 401


async def test_logout_revokes_only_current_session(client, client_for_ip, account):
    first = await login(client, account)
    old_token = client.cookies["session_token"]
    async with client_for_ip("192.0.2.2") as other:
        second = await login(other, account, "email")
        for headers in (
            {},
            {"X-CSRF-Token": second.json()["csrf_token"]},
            {"Origin": "https://other.example", "X-CSRF-Token": first.json()["csrf_token"]},
        ):
            assert (await client.post(LOGOUT, headers=headers)).status_code == 403
            assert (await client.get(ME)).status_code == 200

        logout = await client.post(LOGOUT, headers={"X-CSRF-Token": first.json()["csrf_token"]})
        assert logout.status_code == 204
        assert not logout.content
        assert "session_token" not in client.cookies
        # Повторно предъявляем старую cookie, чтобы проверить отзыв и на сервере.
        client.cookies.set("session_token", old_token)
        assert (await client.get(ME)).status_code == 401
        assert (await other.get(ME)).status_code == 200
