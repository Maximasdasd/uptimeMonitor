from datetime import timedelta

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from uptimemonitor.models import AccountToken, MailJob, User


class MailRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def claim(self):
        now = func.clock_timestamp()
        query = (
            select(MailJob, AccountToken, User)
            .outerjoin(AccountToken, AccountToken.token_id == MailJob.token_id)
            .join(User, User.user_id == MailJob.user_id)
            .where(
                or_(
                    and_(MailJob.status == "pending", MailJob.retry_at <= now),
                    and_(MailJob.status == "sending", MailJob.lease_until <= now),
                )
            )
            .order_by(MailJob.retry_at, MailJob.job_id)
            .limit(1)
            .with_for_update(of=MailJob, skip_locked=True)
        )
        row = (await self.session.execute(query)).first()
        if row:
            job, _, _ = row
            job.attempts += 1
            job.status = "sending"
            job.lease_until = await self.session.scalar(select(now)) + timedelta(minutes=2)
        return row

    async def finish(self, job_id: int, attempt: int, error: str | None, retry: bool):
        # Старый worker не должен перезаписать отмену либо новую попытку.
        query = (
            update(MailJob)
            .where(
                MailJob.job_id == job_id, MailJob.status == "sending", MailJob.attempts == attempt
            )
            .values(last_error=error, lease_until=None)
        )
        if retry:
            delay = timedelta(seconds=30 * 2 ** (attempt - 1))
            query = query.values(status="pending", retry_at=func.clock_timestamp() + delay)
        elif error:
            query = query.values(status="failed", nonce=None)
        else:
            query = query.values(status="sent", nonce=None, sent_at=func.clock_timestamp())
        await self.session.execute(query)
