from datetime import datetime, timedelta
from ipaddress import ip_address

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from uptimemonitor.core.exceptions import ClientAddressError
from uptimemonitor.models.login_attempt import LoginAttempt


class LoginAttemptRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def count_recent(self, ip_address: str, since: datetime) -> int:
        query = (
            select(func.count())
            .select_from(LoginAttempt)
            .where(LoginAttempt.ip_address == ip_address, LoginAttempt.attempted_at > since)
        )
        result = await self.session.execute(query)
        return result.scalar_one()

    async def try_record_attempt(self, client_ip: str) -> bool:
        try:
            normalized_ip = str(ip_address(client_ip))
        except ValueError as exc:
            raise ClientAddressError() from exc
        lock_key = f"login-ip:{normalized_ip}"

        async with self.session.begin():
            await self.session.execute(
                select(func.pg_advisory_xact_lock(func.hashtextextended(lock_key, 0)))
            )
            time_now = await self.session.scalar(select(func.clock_timestamp()))
            since = time_now - timedelta(seconds=60)
            attempted = await self.count_recent(normalized_ip, since)
            if attempted >= 10:
                return False
            else:
                attempts_bd = LoginAttempt(ip_address=normalized_ip, attempted_at=time_now)
                self.session.add(attempts_bd)
                return True
