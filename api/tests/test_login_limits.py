import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import func, select, update

from uptimemonitor.models import LoginAttempt, LoginFailure, UserSession

pytestmark = pytest.mark.anyio
LOGIN = "/api/v1/auth/login"


async def wrong_password(client, login):
    response = await client.post(LOGIN, json={"login": login, "password": "wrong"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_credentials"
    assert "session_token" not in response.cookies


async def test_username_and_email_share_limit_across_ips(client, client_for_ip, account, sessions):
    for field in ("username", "email", "username", "email", "username"):
        await wrong_password(client, account[field])

    credentials = {"login": account["email"], "password": account["password"]}
    async with client_for_ip("192.0.2.2") as other:
        blocked = await other.post(LOGIN, json=credentials)
        assert blocked.status_code == 429
        assert blocked.json()["error"]["code"] == "account_login_limit_exceeded"
        assert "session_token" not in blocked.cookies

        # Сдвигаем одну ошибку за границу окна вместо ожидания пяти минут.
        async with sessions.begin() as db:
            assert await db.scalar(select(func.count()).select_from(LoginFailure)) == 5
            assert await db.scalar(select(func.count()).select_from(UserSession)) == 0
            oldest = await db.scalar(select(func.min(LoginFailure.failure_id)))
            await db.execute(
                update(LoginFailure)
                .where(LoginFailure.failure_id == oldest)
                .values(failed_at=func.now() - timedelta(minutes=6))
            )

        allowed = await other.post(LOGIN, json=credentials)
        assert allowed.status_code == 200
        assert "session_token" in allowed.cookies


async def test_concurrent_logins_after_four_failures(client, client_for_ip, account, sessions):
    for _ in range(4):
        await wrong_password(client, account["username"])

    async with client_for_ip("192.0.2.2") as other:
        responses = await asyncio.gather(
            client.post(LOGIN, json={"login": account["username"], "password": "wrong"}),
            other.post(LOGIN, json={"login": account["email"], "password": "wrong"}),
        )

    # Какой запрос захватит блокировку первым, решает PostgreSQL.
    assert sorted(response.status_code for response in responses) == [401, 429]
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(LoginFailure)) == 5


async def test_ip_limit_is_shared_by_different_logins(client, sessions):
    for i in range(10):
        await wrong_password(client, f"unknown{i}")

    data = {"login": "another", "password": "wrong"}
    blocked = await client.post(LOGIN, json=data)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "ip_login_limit_exceeded"

    async with sessions.begin() as db:
        assert await db.scalar(select(func.count()).select_from(LoginAttempt)) == 10
        await db.execute(
            update(LoginAttempt).values(attempted_at=func.now() - timedelta(seconds=61))
        )

    await wrong_password(client, data["login"])


async def test_only_one_concurrent_attempt_takes_last_ip_slot(client, sessions):
    # Девять предыдущих попыток с того же адреса. Логины разные, лимит аккаунта не мешает.
    async with sessions.begin() as db:
        db.add_all(LoginAttempt(ip_address="192.0.2.1", attempted_at=func.now()) for _ in range(9))

    responses = await asyncio.gather(
        client.post(LOGIN, json={"login": "first", "password": "wrong"}),
        client.post(LOGIN, json={"login": "second", "password": "wrong"}),
    )
    assert sorted(response.status_code for response in responses) == [401, 429]
    blocked = next(response for response in responses if response.status_code == 429)
    assert blocked.json()["error"]["code"] == "ip_login_limit_exceeded"
    async with sessions() as db:
        assert await db.scalar(select(func.count()).select_from(LoginAttempt)) == 10
