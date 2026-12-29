from secrets import token_urlsafe
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from uptimemonitor.core.config import settings
from uptimemonitor.db.database import get_async_session
from uptimemonitor.main import app
from uptimemonitor.models import Base, Role

ORIGIN = "https://test.example"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="session")
def database_url():
    try:
        url = make_url(settings.TEST_DATABASE_URL or "")
    except (ArgumentError, ValueError):
        pytest.fail("Укажи корректный TEST_DATABASE_URL для тестовой PostgreSQL.", pytrace=False)

    if (
        url.drivername != "postgresql+asyncpg"
        or not url.database
        or not url.database.endswith("_test")
        or url.database == settings.DB_NAME
        or url.query
    ):
        pytest.fail(
            "Нужен TEST_DATABASE_URL без query-параметров, с драйвером postgresql+asyncpg "
            "и отдельной базой с окончанием _test.",
            pytrace=False,
        )
    return url


@pytest.fixture
async def sessions(database_url, monkeypatch):
    # У всех подключений одного теста общая схема. Коммиты видны другим запросам.
    schema = f"auth_{uuid4().hex}"
    engine = create_async_engine(
        database_url,
        connect_args={"server_settings": {"search_path": schema}, "timeout": 5},
        hide_parameters=True,
    )
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def test_session():
        async with factory() as session:
            yield session

    try:
        async with engine.begin() as connection:
            if await connection.scalar(select(func.current_database())) != database_url.database:
                pytest.fail("Подключение ведёт в другую базу.", pytrace=False)
            await connection.execute(CreateSchema(schema))
            await connection.run_sync(Base.metadata.create_all)
            await connection.execute(Role.__table__.insert(), [{"name": "user"}, {"name": "admin"}])

        try:
            monkeypatch.setitem(app.dependency_overrides, get_async_session, test_session)
            monkeypatch.setattr(settings, "allowed_origins", (ORIGIN,))
            monkeypatch.setattr(settings, "MAIL_TOKEN_KEY", SecretStr(token_urlsafe(48)))
            yield factory
        finally:
            # Удаляем только свою схему после успешного CREATE и фиксации транзакции.
            async with engine.begin() as connection:
                await connection.execute(DropSchema(schema, cascade=True))
    finally:
        await engine.dispose()


@pytest.fixture
def client_for_ip(sessions):
    def create_client(ip):
        transport = ASGITransport(app=app, client=(ip, 12345))
        return AsyncClient(transport=transport, base_url=ORIGIN, headers={"Origin": ORIGIN})

    return create_client


@pytest.fixture
async def client(client_for_ip):
    async with client_for_ip("192.0.2.1") as browser:
        yield browser


@pytest.fixture
async def account(client):
    data = {"username": "tester", "email": "tester@example.org", "password": token_urlsafe(24)}
    response = await client.post("/api/v1/auth/register", json=data)
    assert response.status_code == 201
    return data
