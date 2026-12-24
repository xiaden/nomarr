"""Song ORM model."""

from sqlalchemy import (
    BigInteger,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from nomarr.persistence.models.base import Base


class Song(Base):
    """Represents a single audio file within a library."""

    __tablename__ = "songs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    library_id: Mapped[int] = mapped_column(ForeignKey("libraries.id", ondelete="CASCADE"), nullable=False, index=True)
    folder_id: Mapped[int | None] = mapped_column(
        ForeignKey("library_folders.id", ondelete="SET NULL"), nullable=True, index=True
    )
    path: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_path: Mapped[str] = mapped_column(Text, nullable=False)
    file_size: Mapped[int] = mapped_column(BigInteger)
    modified_time: Mapped[int] = mapped_column(BigInteger)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Fingerprints run to several KB: TEXT, with a hash index (equality lookups only).
    chromaprint: Mapped[str | None] = mapped_column(Text, nullable=True)
    needs_tagging: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    is_valid: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    tagged: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    calibration_hash: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    write_claimed_by: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    last_tagged_at: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    scanned_at: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[int] = mapped_column(BigInteger)
    # What the file was before Nomarr converted it, and why it should be re-acquired
    # (Curate > Formats). Nomarr's own record: never written into the file.
    conversion_source: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reacquire_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Which season the song belongs to (a name in constants/seasons.py), whether that is confirmed, suggested
    # by evidence or rejected, and where it came from. Nomarr's own record: never written into the file.
    season: Mapped[str | None] = mapped_column(String(32), nullable=True)
    season_status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    season_source: Mapped[str | None] = mapped_column(String(16), nullable=True)
    season_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    season_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    season_decided_at: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    __table_args__ = (
        UniqueConstraint("library_id", "path", name="uq_songs_library_path"),
        UniqueConstraint("library_id", "normalized_path", name="uq_songs_library_norm_path"),
        Index("ix_songs_needs_tagging_valid", "needs_tagging", "is_valid"),
        Index("ix_songs_chromaprint", "chromaprint", postgresql_using="hash"),
        Index("ix_songs_library_tagged", "library_id", "tagged"),
        Index("ix_songs_reacquire_reason", "reacquire_reason"),
        Index("ix_songs_season_status", "season", "season_status"),
        # Anchored folder-prefix LIKE ('<folder>/%') as an index range. The
        # collation-aware unique index above cannot serve it on en_US.utf8, and the
        # trigram GIN index costs ~80 ms cold per folder (#173).
        Index(
            "ix_songs_library_norm_path_prefix",
            "library_id",
            "normalized_path",
            postgresql_ops={"normalized_path": "text_pattern_ops"},
        ),
    )
