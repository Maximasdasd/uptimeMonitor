from datetime import datetime

from sqlalchemy import DateTime, Index
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.orm import Mapped, mapped_column

from uptimemonitor.models.base import Base


class LoginAttempt(Base):
    __tablename__ = "login_attempts"
    attempt_id: Mapped[int] = mapped_column(primary_key=True)
    ip_address: Mapped[str] = mapped_column(INET)
    attempted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (Index("idx_ip_attempted_at", "ip_address", "attempted_at"),)
