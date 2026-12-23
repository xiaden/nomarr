"""LidarrNotice ORM model — a folder Lidarr has yet to be told changed."""

from sqlalchemy import BigInteger, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from nomarr.persistence.models.base import Base


class LidarrNotice(Base):
    """One folder whose files Nomarr renamed or replaced, waiting for Lidarr to rescan it."""

    __tablename__ = "lidarr_notices"

    folder: Mapped[str] = mapped_column(Text, primary_key=True)
    queued_at: Mapped[int] = mapped_column(BigInteger, nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    next_try_at: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
