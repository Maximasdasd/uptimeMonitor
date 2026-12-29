import asyncio
import smtplib
from datetime import timedelta
from email import policy
from email.parser import BytesParser
from hashlib import sha256
from secrets import token_urlsafe
from urllib.parse import urlsplit

import pytest
from sqlalchemy import func, select, update

from uptimemonitor.core.config import settings
from uptimemonitor.dispatcher import deliver_one
from uptimemonitor.models import AccountToken, MailJob, User

pytestmark = pytest.mark.anyio
AUTH = "/api/v1/auth/"
ME = "/api/v1/me"


async def login(client, account):
    response = await client.post(
        AUTH + "login", json={"login": account["email"], "password": account["password"]}
    )
    assert response.status_code == 200
    return {"X-CSRF-Token": response.json()["csrf_token"]}


async def receive(sessions, path="verify-email"):
    messages = []
    assert await deliver_one(sessions, messages.append)
    (message,) = messages
    content = message.get_body(preferencelist=("plain",)).get_content()
    assert f"/{path}#token=" in content
    return content.split("#token=")[1].split()[0]


async def test_registration_rollback(client, sessions, monkeypatch):
    data = {"username": "tester", "email": "tester@example.org", "password": token_urlsafe(24)}
    monkeypatch.setattr(settings, "MAIL_TOKEN_KEY", None)
    assert (await client.post(AUTH + "register", json=data)).status_code == 503
    async with sessions() as db:
        for model in (User, MailJob, AccountToken):
            assert await db.scalar(select(func.count()).select_from(model)) == 0


async def test_verify_once(client, account, sessions):
    headers = await login(client, account)
    me = (await client.get(ME)).json()
    assert not me["email_verified"] and me["verification_delivery"] == "pending"
    raw = await receive(sessions)
    async with sessions() as db:
        token = await db.scalar(select(AccountToken))
        assert token.token_hash == sha256(raw.encode()).hexdigest()
        assert abs(token.expires_at - token.created_at - timedelta(hours=24)) < timedelta(seconds=5)
        assert await db.scalar(select(MailJob.nonce)) is None
    responses = await asyncio.gather(
        *(client.post(AUTH + "verify-email", json={"token": raw}) for _ in range(2))
    )
    assert sorted(r.status_code for r in responses) == [204, 400]
    assert (await client.get(ME)).json()["email_verified"]
    assert (await client.post(AUTH + "resend-verification", headers=headers)).status_code == 409


async def test_verification_permissions(client, account, sessions):
    path = AUTH + "resend-verification"
    assert (await client.post(path)).status_code == 401
    await login(client, account)
    assert (await client.post(path)).status_code == 403
    raw = await receive(sessions)
    response = await client.post(
        AUTH + "verify-email", json={"token": raw}, headers={"Origin": "https://other.example"}
    )
    assert response.status_code == 403
    assert raw not in response.text
    assert not (await client.get(ME)).json()["email_verified"]


async def test_resend_limits_and_revocation(client, account, sessions):
    headers = await login(client, account)
    raw = await receive(sessions)
    path = AUTH + "resend-verification"
    assert (await client.post(path, headers=headers)).status_code == 429
    for _ in range(4):
        async with sessions.begin() as db:
            await db.execute(
                update(AccountToken).values(
                    created_at=AccountToken.created_at - timedelta(seconds=61)
                )
            )
        assert (await client.post(path, headers=headers)).status_code == 202
    async with sessions.begin() as db:
        await db.execute(
            update(AccountToken).values(created_at=AccountToken.created_at - timedelta(seconds=61))
        )
    assert (await client.post(path, headers=headers)).status_code == 429
    assert (await client.post(AUTH + "verify-email", json={"token": raw})).status_code == 400
    latest = await receive(sessions)
    async with sessions.begin() as db:
        await db.execute(update(AccountToken).values(expires_at=func.now()))
    assert (await client.post(AUTH + "verify-email", json={"token": latest})).status_code == 400


async def test_mail_retry_and_terminal_failure(client, account, sessions):
    def temporary(message):
        raise smtplib.SMTPDataError(451, b"later")

    def permanent(message):
        raise smtplib.SMTPRecipientsRefused({message["To"]: (550, b"unknown")})

    await login(client, account)
    assert await deliver_one(sessions, temporary)
    assert not await deliver_one(sessions, temporary)
    async with sessions.begin() as db:
        await db.execute(update(MailJob).values(retry_at=func.now()))
    assert await deliver_one(sessions, permanent)
    assert (await client.get(ME)).json()["verification_delivery"] == "failed"
    async with sessions() as db:
        job = await db.scalar(select(MailJob))
        assert job.attempts == 2 and job.nonce is None
        assert job.last_error == "SMTPRecipientsRefused"


async def test_dispatcher_concurrency_and_recovery(account, sessions):
    async with sessions.begin() as db:
        await db.execute(
            update(MailJob).values(status="sending", lease_until=func.now() - timedelta(minutes=1))
        )
    sent = []
    await asyncio.gather(deliver_one(sessions, sent.append), deliver_one(sessions, sent.append))
    assert len(sent) == 1
    assert not await deliver_one(sessions, sent.append)


async def test_local_smtp_to_verification_page(client, account, sessions, monkeypatch):
    # Минимальный SMTP-приёмник слушает только временный порт loopback.
    inbox = []

    async def accept(reader, writer):
        writer.write(b"220 localhost ready\r\n")
        try:
            while line := await reader.readline():
                if line.lower().startswith(b"data"):
                    writer.write(b"354 end with dot\r\n")
                    data = await reader.readuntil(b"\r\n.\r\n")
                    inbox.append(BytesParser(policy=policy.default).parsebytes(data))
                elif line.lower().startswith(b"quit"):
                    writer.write(b"221 bye\r\n")
                    break
                writer.write(b"250 OK\r\n")
                await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

    async with await asyncio.start_server(accept, "127.0.0.1", 0) as server:
        monkeypatch.setattr(settings, "SMTP_SECURITY", "plain")
        monkeypatch.setattr(settings, "SMTP_FROM", "noreply@example.org")
        monkeypatch.setattr(settings, "SMTP_HOST", "127.0.0.1")
        monkeypatch.setattr(settings, "SMTP_PORT", server.sockets[0].getsockname()[1])
        assert await deliver_one(sessions)
    (message,) = inbox
    assert message["To"] == account["email"]
    link = next(
        line
        for line in message.get_body(("plain",)).get_content().splitlines()
        if "#token=" in line
    )
    assert link in message.get_body(("html",)).get_content()
    url = urlsplit(link)
    assert url.path == "/verify-email" and not url.query
    page = await client.get(url.path)
    assert page.status_code == 200 and page.headers["referrer-policy"] == "no-referrer"
    response = await client.post(
        AUTH + "verify-email", json={"token": url.fragment.removeprefix("token=")}
    )
    assert response.status_code == 204
