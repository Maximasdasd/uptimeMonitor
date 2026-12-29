from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from uptimemonitor.models.base import Base


class MailJob(Base):
    __tablename__ = "mail_outbox"

    job_id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id"))
    token_id: Mapped[int | None] = mapped_column(
        ForeignKey("account_tokens.token_id", ondelete="SET NULL"), unique=True
    )
    message_type: Mapped[str] = mapped_column(String(32))
    nonce: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default="pending")
    attempts: Mapped[int] = mapped_column(default=0)
    retry_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(String(48))

    __table_args__ = (Index("idx_mail_status_retry", "status", "retry_at"),)
