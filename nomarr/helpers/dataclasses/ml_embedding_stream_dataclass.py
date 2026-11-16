"""Domain value for a persisted per-patch embedding stream (ADR-038).

A song's backbone produces one embedding per patch (a short overlapping window
of audio). Storing the whole stream, not only the pooled track vector, lets
segmentation and pooling change later without re-running the models.
Encoding and decoding live in ``ml_embedding_stream_comp``.
"""

from __future__ import annotations

from dataclasses import dataclass

FLOAT16_BYTES = 2


@dataclass(frozen=True, slots=True)
class EmbeddingStream:
    """Per-patch embeddings and loudness for one ``(song, backbone)`` pair.

    ``embeddings`` is ``[n_patches, embed_dim]`` little-endian float16 in C
    order; ``loudness_db`` is one little-endian float16 RMS level (dBFS) per
    patch. ``patch_seconds`` is each patch's length and ``hop_seconds`` the
    stride between patch starts, so patch ``i`` covers
    ``[i * hop_seconds, i * hop_seconds + patch_seconds)``.
    """

    backbone: str
    n_patches: int
    embed_dim: int
    patch_seconds: float
    hop_seconds: float
    embeddings: bytes
    loudness_db: bytes

    def __post_init__(self) -> None:
        if not isinstance(self.backbone, str) or not self.backbone.strip():
            raise ValueError("EmbeddingStream.backbone must not be blank")
        if self.n_patches < 1 or self.embed_dim < 1:
            raise ValueError("EmbeddingStream needs at least one patch and one dimension")
        if not (self.patch_seconds > 0 and self.hop_seconds > 0):
            raise ValueError("EmbeddingStream patch and hop lengths must be positive")
        if len(self.embeddings) != self.n_patches * self.embed_dim * FLOAT16_BYTES:
            raise ValueError("EmbeddingStream.embeddings does not match n_patches x embed_dim float16")
        if len(self.loudness_db) != self.n_patches * FLOAT16_BYTES:
            raise ValueError("EmbeddingStream.loudness_db does not match n_patches float16")


__all__ = ["EmbeddingStream"]
