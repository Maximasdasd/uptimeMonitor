from datetime import datetime

from sqlalchemy import DateTime, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from uptimemonitor.models.base import Base


class LoginFailure(Base):
    __tablename__ = "login_failures"
    failure_id: Mapped[int] = mapped_column(primary_key=True)
    account_key: Mapped[str] = mapped_column(String(70))
    failed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (Index("idx_account_failed_at", "account_key", "failed_at"),)
