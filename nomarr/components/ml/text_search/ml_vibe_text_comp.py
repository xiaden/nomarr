"""The vibe model's text side: a typed description in, one 512-number vector out.

The encoder (``vibe/text_encoder_int8.onnx``, Qwen3-Embedding-0.6B, 8-bit weights) runs on the CPU
and loads on the first search, not at startup, because it is 800 MB. The model was trained with an
instruction in front of every query; it is read from the model's ``config.json``. Vectors of recent
queries are kept, so the same search twice costs no model run.
"""

from __future__ import annotations

import json
import logging
import threading
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, cast

import numpy as np

from nomarr.components.ml.onnx import ml_session_comp
from nomarr.components.ml.text_search.ml_qwen_tokenizer_comp import QwenTokenizer
from nomarr.components.ml.text_search.ml_vibe_audio_comp import normalise, vibe_model_tag

if TYPE_CHECKING:
    import onnxruntime as ort

from nomarr.helpers.constants.text_search import (
    TEXT_SEARCH_QUERY_CACHE,
    VIBE_AUDIO_FILE,
    VIBE_CONFIG_FILE,
    VIBE_MANIFEST_FILE,
    VIBE_MAX_TOKENS,
    VIBE_MODEL_DIR,
    VIBE_TEXT_FILE,
    VIBE_TOKENIZER_FILE,
)

logger = logging.getLogger(__name__)

_WARNED_BROKEN: set[str] = set()
"""Model folders already reported as unreadable, so the polling callers log it once, not on every call."""


@dataclass(frozen=True)
class VibeModelFiles:
    """Where the vibe model's files are, and which version of the model they are."""

    audio: Path
    text: Path
    tokenizer: Path
    config: Path
    tag: str


def _warn_once(root: Path, problem: str) -> None:
    """Log that the vibe model in *root* counts as not installed, once per folder until it reads again."""
    if str(root) not in _WARNED_BROKEN:
        _WARNED_BROKEN.add(str(root))
        logger.warning("[text-search] The vibe model in %s %s, so it counts as not installed", root, problem)


def find_vibe_model(models_dir: str | Path) -> VibeModelFiles | None:
    """The vibe model under *models_dir*, or ``None`` when it is not installed (text search is then off).

    A model whose ``config.json`` or manifest cannot be read, or whose files are there without a manifest,
    counts as not installed, with one warning per folder: a damaged optional model never stops tagging
    or the pages that list vector backbones.
    """
    root = Path(models_dir) / VIBE_MODEL_DIR
    audio, text = root / VIBE_AUDIO_FILE, root / VIBE_TEXT_FILE
    tokenizer, config, manifest = root / VIBE_TOKENIZER_FILE, root / VIBE_CONFIG_FILE, root / VIBE_MANIFEST_FILE
    model_files = (audio, text, tokenizer, config, root / (VIBE_TEXT_FILE + ".data"))
    if not all(p.is_file() for p in model_files):
        return None
    if not manifest.is_file():
        _warn_once(root, f"has no {VIBE_MANIFEST_FILE}; run scripts/tools/fetch_vibe_model.py to write it")
        return None
    try:
        tag = vibe_model_tag(config, manifest)
    except (OSError, ValueError) as error:
        _warn_once(root, f"is unreadable: {error}")
        return None
    _WARNED_BROKEN.discard(str(root))
    return VibeModelFiles(audio=audio, text=text, tokenizer=tokenizer, config=config, tag=tag)


class VibeTextEncoder:
    """Encodes queries to the vector space the songs live in. Safe to call from several threads."""

    def __init__(self, files: VibeModelFiles, threads: int) -> None:
        self._files = files
        self._threads = threads
        self._lock = threading.Lock()
        self._session: object | None = None
        self._tokenizer: QwenTokenizer | None = None
        self._prompt = json.loads(files.config.read_text(encoding="utf-8"))["text"]["prompt"]
        self._recent: OrderedDict[str, np.ndarray] = OrderedDict()

    @property
    def loaded(self) -> bool:
        """True once the encoder has been read into memory."""
        return self._session is not None

    def _load(self) -> None:
        ml_session_comp.require()
        import onnxruntime as ort_runtime

        options = ort_runtime.SessionOptions()
        options.intra_op_num_threads = self._threads
        options.inter_op_num_threads = 1
        self._session = ort_runtime.InferenceSession(str(self._files.text), options, providers=["CPUExecutionProvider"])
        self._tokenizer = QwenTokenizer(self._files.tokenizer)

    def embed_query(self, query: str) -> np.ndarray:
        """The 512-number vector of *query* (length 1)."""
        key = query.strip()
        with self._lock:
            hit = self._recent.get(key)
            if hit is not None:
                self._recent.move_to_end(key)
                return hit
            if self._session is None or self._tokenizer is None:
                self._load()
            assert self._session is not None
            assert self._tokenizer is not None
            ids, mask = self._tokenizer.encode_batch([self._prompt + key], VIBE_MAX_TOKENS)
            session = cast("ort.InferenceSession", self._session)
            out = session.run(
                None,
                {"input_ids": np.asarray(ids, dtype=np.int64), "attention_mask": np.asarray(mask, dtype=np.int64)},
            )[0]
            vector: np.ndarray = normalise(np.asarray(out, dtype=np.float32))[0]
            self._recent[key] = vector
            while len(self._recent) > TEXT_SEARCH_QUERY_CACHE:
                self._recent.popitem(last=False)
            return vector

    def unload(self) -> None:
        """Give the memory back (the encoder loads again on the next search)."""
        with self._lock:
            self._session = None
            self._tokenizer = None
