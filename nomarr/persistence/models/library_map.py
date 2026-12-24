"""Library map ORM models: one fitted layout per backbone and one point per song in it."""

from sqlalchemy import BigInteger, Float, ForeignKey, Integer, LargeBinary, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from nomarr.persistence.models.base import Base


class LibraryMapLayout(Base):
    """The fitted layout of one backbone: algorithm, parameters, projection basis and the counts it was built from."""

    __tablename__ = "library_map_layouts"

    backbone_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    algorithm: Mapped[str] = mapped_column(String(50), nullable=False)
    params: Mapped[dict[str, float]] = mapped_column(JSONB, nullable=False)
    basis: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    origin_x: Mapped[float] = mapped_column(Float, nullable=False)
    origin_y: Mapped[float] = mapped_column(Float, nullable=False)
    scale: Mapped[float] = mapped_column(Float, nullable=False)
    space_origin_x: Mapped[float] = mapped_column(Float, nullable=False)
    space_origin_y: Mapped[float] = mapped_column(Float, nullable=False)
    space_origin_z: Mapped[float] = mapped_column(Float, nullable=False)
    space_scale: Mapped[float] = mapped_column(Float, nullable=False)
    built_count: Mapped[int] = mapped_column(Integer, nullable=False)
    placed_count: Mapped[int] = mapped_column(Integer, nullable=False)
    vector_count: Mapped[int] = mapped_column(Integer, nullable=False)
    vector_updated_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    built_at_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    revision: Mapped[int] = mapped_column(BigInteger, nullable=False)


class LibraryMapPoint(Base):
    """One song's place on a backbone's map: flat (``x``, ``y``; unit square) and in 3-D (``space_*``; unit cube)."""

    __tablename__ = "library_map_points"

    song_id: Mapped[int] = mapped_column(ForeignKey("songs.id", ondelete="CASCADE"), primary_key=True)
    backbone_id: Mapped[str] = mapped_column(
        ForeignKey("library_map_layouts.backbone_id", ondelete="CASCADE"), primary_key=True, index=True
    )
    x: Mapped[float] = mapped_column(Float, nullable=False)
    y: Mapped[float] = mapped_column(Float, nullable=False)
    space_x: Mapped[float] = mapped_column(Float, nullable=False)
    space_y: Mapped[float] = mapped_column(Float, nullable=False)
    space_z: Mapped[float] = mapped_column(Float, nullable=False)
