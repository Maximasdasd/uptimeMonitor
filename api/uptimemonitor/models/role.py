from typing import TYPE_CHECKING

from sqlalchemy import String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from uptimemonitor.models.base import Base

if TYPE_CHECKING:
    from uptimemonitor.models.users_model import User


class Role(Base):
    __tablename__ = "role"
    role_id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))

    users: Mapped[list["User"]] = relationship(back_populates="role")

    __table_args__ = (UniqueConstraint("name", name="uq_role_name"),)
