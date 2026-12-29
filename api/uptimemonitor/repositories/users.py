from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from uptimemonitor.models.role import Role
from uptimemonitor.models.users_model import User


class UserRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email)
        result = await self.session.execute(stmt)

        return result.scalar_one_or_none()

    async def get_by_username(self, username: str) -> User | None:
        stmt = select(User).where(User.username == username)
        result = await self.session.execute(stmt)

        return result.scalar_one_or_none()

    async def register(self, username: str, email: str, password_hash: str) -> User:
        role_id = await self.session.scalar(select(Role.role_id).where(Role.name == "user"))
        if role_id is None:
            raise RuntimeError("Начальная роль user отсутствует в базе")
        created_at = datetime.now(UTC)
        user = User(
            username=username,
            email=email,
            password_hash=password_hash,
            role_id=role_id,
            created_at=created_at,
        )
        self.session.add(user)
        await self.session.flush()
        return user

    async def lock(self, user_id: int) -> User | None:
        return await self.session.get(User, user_id, with_for_update=True, populate_existing=True)

    async def get_by_id(self, user_id: int) -> User | None:
        return await self.session.get(User, user_id)
