"""LidarrRequest ORM model — a song sent to Lidarr to be fetched again."""

from sqlalchemy import BigInteger, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from nomarr.persistence.models.base import Base


class LidarrRequest(Base):
    """What became of sending one song's album to Lidarr (keyed by the song's locator)."""

    __tablename__ = "lidarr_requests"

    library_uuid: Mapped[str] = mapped_column(String(36), primary_key=True)
    normalized_path: Mapped[str] = mapped_column(Text, primary_key=True)
    album_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    outcome: Mapped[str] = mapped_column(String(20), nullable=False)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    requested_at: Mapped[int] = mapped_column(BigInteger, nullable=False)
