"""MlEmbeddingStream ORM model — tracks embedding computation progress."""

from sqlalchemy import BigInteger, Float, ForeignKey, Integer, LargeBinary, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from nomarr.persistence.models.base import Base


class MlEmbeddingStream(Base):
    """Per-patch backbone embeddings and loudness for one song/backbone pair (ADR-038 stream)."""

    __tablename__ = "ml_embedding_streams"
    __table_args__ = (UniqueConstraint("song_id", "backbone_id", name="uq_ml_embedding_streams_song_backbone"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    song_id: Mapped[int] = mapped_column(ForeignKey("songs.id", ondelete="CASCADE"), nullable=False, index=True)
    backbone_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    n_patches: Mapped[int] = mapped_column(Integer, nullable=False)
    embed_dim: Mapped[int] = mapped_column(Integer, nullable=False)
    patch_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    hop_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    embeddings: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    loudness_db: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[int] = mapped_column(BigInteger)
