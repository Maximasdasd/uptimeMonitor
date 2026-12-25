from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from uptimemonitor.models.login_failure import LoginFailure


class LoginFailureRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def count_recent(self, account_key: str, since: datetime) -> int:
        query = (
            select(func.count())
            .select_from(LoginFailure)
            .where(LoginFailure.account_key == account_key, LoginFailure.failed_at > since)
        )
        result = await self.session.execute(query)
        return result.scalar_one()

    async def lock_account(self, account_key: str) -> None:
        await self.session.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended(account_key, 0)))
        )

    def record_failure(self, account_key, failed_at):
        failure = LoginFailure(account_key=account_key, failed_at=failed_at)
        self.session.add(failure)

    async def current_time(self):
        time_now = await self.session.scalar(select(func.clock_timestamp()))
        return time_now
