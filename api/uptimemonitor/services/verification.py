from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from uptimemonitor.core.exceptions import (
    AlreadyVerified,
    InvalidActionToken,
    MailLimit,
    SessionNotFoundError,
)
from uptimemonitor.core.security import SecurityService
from uptimemonitor.models import MailJob, User, UserSession
from uptimemonitor.repositories.account_token import AccountTokenRepository
from uptimemonitor.repositories.session import SessionRepository
from uptimemonitor.repositories.users import UserRepository

PURPOSE = "verification"


class VerificationService:
    def __init__(self, session: AsyncSession, security: SecurityService):
        self.session = session
        self.security = security
        self.users = UserRepository(session)
        self.sessions = SessionRepository(session)
        self.tokens = AccountTokenRepository(session)

    async def issue(self, user: User) -> None:
        """Вызывается внутри транзакции регистрации или повторной отправки."""
        nonce = self.security.generate_token()
        raw = self.security.mail_token(nonce, PURPOSE, user.user_id, user.email)
        expires_at = await self.tokens.current_time() + timedelta(hours=24)
        token = await self.tokens.create(
            user.user_id, PURPOSE, self.security.hash_token(raw), expires_at
        )
        self.session.add(
            MailJob(
                user_id=user.user_id, token_id=token.token_id, message_type=PURPOSE, nonce=nonce
            )
        )

    async def resend(self, current: UserSession) -> None:
        async with self.session.begin():
            user = await self.users.lock(current.user_id)
            if user is None or not await self.sessions.get_active_by_token_hash(current.token_hash):
                raise SessionNotFoundError()
            if user.email_verified_at is not None:
                raise AlreadyVerified()
            if not await self.tokens.can_send(
                user.user_id, PURPOSE, await self.tokens.current_time()
            ):
                raise MailLimit()
            await self.tokens.revoke(user.user_id, PURPOSE)
            await self.issue(user)

    async def verify(self, raw: str) -> None:
        digest = self.security.hash_token(raw)
        async with self.session.begin():
            candidate = await self.tokens.active(digest, PURPOSE)
            if candidate is None:
                raise InvalidActionToken()
            # Повторная отправка и подтверждение блокируют строки в одном порядке.
            user = await self.users.lock(candidate.user_id)
            token = await self.tokens.active(digest, PURPOSE, lock=True)
            if user is None or user.email_verified_at is not None or token is None:
                raise InvalidActionToken()
            now = await self.tokens.current_time()
            if token.expires_at <= now:
                raise InvalidActionToken()
            token.used_at = now
            user.email_verified_at = now
            await self.tokens.cancel_pending(user.user_id, PURPOSE)

    async def delivery_status(self, user_id: int) -> str | None:
        return await self.tokens.latest_status(user_id, PURPOSE)
