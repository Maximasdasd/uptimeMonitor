from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from uptimemonitor.models import AccountToken, MailJob


class AccountTokenRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def current_time(self) -> datetime:
        return await self.session.scalar(select(func.clock_timestamp()))

    async def create(
        self, user_id: int, purpose: str, token_hash: str, expires_at: datetime
    ) -> AccountToken:
        token = AccountToken(
            user_id=user_id,
            purpose=purpose,
            token_hash=token_hash,
            expires_at=expires_at,
            created_at=func.clock_timestamp(),
        )
        self.session.add(token)
        await self.session.flush()
        return token

    async def active(self, digest: str, purpose: str, *, lock: bool = False) -> AccountToken | None:
        query = select(AccountToken).where(
            AccountToken.token_hash == digest,
            AccountToken.purpose == purpose,
            AccountToken.revoked_at.is_(None),
            AccountToken.used_at.is_(None),
            AccountToken.expires_at > func.clock_timestamp(),
        )
        if lock:
            query = query.with_for_update().execution_options(populate_existing=True)
        return await self.session.scalar(query)

    async def revoke(self, user_id: int, purpose: str) -> None:
        query = update(AccountToken).where(
            AccountToken.user_id == user_id,
            AccountToken.revoked_at.is_(None),
            AccountToken.used_at.is_(None),
        )
        query = query.where(AccountToken.purpose == purpose)
        await self.session.execute(query.values(revoked_at=func.clock_timestamp()))
        await self.cancel_pending(user_id, purpose)

    async def cancel_pending(self, user_id: int, purpose: str):
        query = update(MailJob).where(
            MailJob.user_id == user_id, MailJob.status.in_(("pending", "sending"))
        )
        query = query.where(MailJob.message_type == purpose)
        await self.session.execute(query.values(status="cancelled", nonce=None, lease_until=None))

    async def can_send(self, user_id: int, purpose: str, now: datetime) -> bool:
        dates = (
            await self.session.scalars(
                select(AccountToken.created_at)
                .where(
                    AccountToken.user_id == user_id,
                    AccountToken.purpose == purpose,
                    AccountToken.created_at > now - timedelta(hours=1),
                )
                .order_by(AccountToken.created_at.desc())
                .limit(5)
            )
        ).all()
        return len(dates) < 5 and (not dates or dates[0] <= now - timedelta(minutes=1))

    async def latest_status(self, user_id: int, purpose: str) -> str | None:
        return await self.session.scalar(
            select(MailJob.status)
            .where(MailJob.user_id == user_id, MailJob.message_type == purpose)
            .order_by(MailJob.job_id.desc())
            .limit(1)
        )
