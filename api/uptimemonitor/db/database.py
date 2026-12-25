from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from uptimemonitor.core.config import settings

engine = create_async_engine(settings.database_url, echo=False, hide_parameters=True)

async_session_maker = async_sessionmaker(engine, expire_on_commit=False)


async def get_async_session():
    """генератор сессий для ендпоинтов"""
    async with async_session_maker() as async_session:
        yield async_session
