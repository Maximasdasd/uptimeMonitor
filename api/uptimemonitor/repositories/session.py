from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from uptimemonitor.models.sessions_model import UserSession


class SessionRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self, user_id: int, token_hash: str, csrf_token: str, expires_at: datetime
    ) -> UserSession:
        user_session = UserSession(
            user_id=user_id, token_hash=token_hash, csrf_token=csrf_token, expires_at=expires_at
        )
        try:
            self.session.add(user_session)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return user_session

    async def get_active_by_token_hash(self, token_hash: str) -> UserSession | None:
        query = select(UserSession).where(
            UserSession.token_hash == token_hash,
            UserSession.expires_at > func.now(),
            UserSession.revoked_at.is_(None),
        )
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def revoke(self, session_id: int) -> None:
        query = (
            update(UserSession)
            .where(
                UserSession.session_id == session_id,
                UserSession.revoked_at.is_(None),
            )
            .values(revoked_at=func.now())
        )
        try:
            await self.session.execute(query)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
