import asyncio
import logging
import smtplib
from datetime import UTC, datetime

from sqlalchemy.exc import SQLAlchemyError

from uptimemonitor.core.exceptions import MailUnavailable
from uptimemonitor.core.security import security_service
from uptimemonitor.db.database import async_session_maker
from uptimemonitor.mail import account_message, send_smtp
from uptimemonitor.repositories.mail import MailRepository

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 5


async def deliver_one(factory=async_session_maker, send=send_smtp) -> bool:
    async with factory.begin() as session:
        row = await MailRepository(session).claim()
        if row is None:
            return False
        job, token, user = row
        if (
            token is None
            or token.used_at
            or token.revoked_at
            or user.email_verified_at is not None
            or token.user_id != user.user_id
            or token.purpose != job.message_type
            or token.expires_at <= datetime.now(UTC)
        ):
            job.status = "cancelled"
            job.lease_until = None
            job.nonce = None
            return True
        job_id, attempt = job.job_id, job.attempts
        recipient, purpose, nonce, digest = (
            user.email,
            job.message_type,
            job.nonce,
            token.token_hash,
        )
        user_id = user.user_id

    error = None
    retry = False
    try:
        if attempt > MAX_ATTEMPTS or not nonce:
            raise ValueError("Invalid job")
        raw = security_service.mail_token(nonce, purpose, user_id, recipient)
        if security_service.hash_token(raw) != digest:
            raise MailUnavailable()
        message = account_message(recipient, purpose, raw)
        await asyncio.to_thread(send, message)
    except (OSError, ValueError, MailUnavailable) as exc:
        # SMTP-ответ может содержать персональные данные. Храним только тип ошибки.
        error = type(exc).__name__
        if isinstance(exc, smtplib.SMTPRecipientsRefused):
            retry = any(code < 500 for code, _ in exc.recipients.values())
        elif isinstance(exc, smtplib.SMTPResponseException):
            retry = 400 <= exc.smtp_code < 500
        else:
            retry = isinstance(exc, OSError)
        retry = retry and attempt < MAX_ATTEMPTS
        logger.warning("mail job=%s attempt=%s error=%s", job_id, attempt, error)
    async with factory.begin() as session:
        await MailRepository(session).finish(job_id, attempt, error, retry)
    return True


async def main():
    security_service.mail_key()
    while True:
        try:
            if not await deliver_one():
                await asyncio.sleep(2)
        except (SQLAlchemyError, OSError, TimeoutError) as exc:
            logger.error("Mail queue unavailable: %s", type(exc).__name__)
            await asyncio.sleep(5)


if __name__ == "__main__":
    asyncio.run(main())
