"""A pair of songs the user reviewed in Curate > Duplicates and decided to keep both."""

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from nomarr.persistence.models.base import Base


class SongDuplicateDismissal(Base):
    """One reviewed pair (``song_a_id`` < ``song_b_id``); gone with either song."""

    __tablename__ = "song_duplicate_dismissals"

    song_a_id: Mapped[int] = mapped_column(ForeignKey("songs.id", ondelete="CASCADE"), primary_key=True)
    song_b_id: Mapped[int] = mapped_column(ForeignKey("songs.id", ondelete="CASCADE"), primary_key=True, index=True)
    created_at: Mapped[int] = mapped_column(BigInteger, nullable=False)

    __table_args__ = (CheckConstraint("song_a_id < song_b_id", name="ck_song_duplicate_dismissals_order"),)
