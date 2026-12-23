"""Qwen byte-level BPE tokenizer in plain Python (the text side of the vibe model).

The vibe text encoder is a fine-tuned Qwen3-Embedding-0.6B, so it reads Qwen2 token ids. The
reference tokenizer is the ``tokenizers`` library, which is not a Nomarr dependency; this reads the
same ``tokenizer.json`` and gives the same ids (``tests`` check it against the model's own parity
vectors). A query is one short line, so speed is not a concern.

Steps, as ``tokenizer.json`` declares them: NFC normalisation; split into words by the Qwen2
pattern (written out by hand because ``re`` has no ``\\p{L}``); map each word's UTF-8 bytes to the
GPT-2 printable characters; merge by rank; look the pieces up. The template adds
``<|endoftext|>`` at the end, and the batch is padded on the left. A text over the token limit is
cut before the end token is added, so the end token always stays (the text model pools on the last
token): this is what the reference gives, ``tokenizers`` with ``enable_truncation(256)`` keeps the
post-processor's end token and cuts the words.
"""

from __future__ import annotations

import itertools
import json
import unicodedata
from functools import lru_cache
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

_CONTRACTIONS = ("s", "t", "re", "ve", "m", "ll", "d")


@lru_cache(maxsize=1)
def _byte_to_char() -> dict[int, str]:
    """GPT-2's map from each byte to a printable character."""
    printable = [*range(ord("!"), ord("~") + 1), *range(0xA1, 0xAC + 1), *range(0xAE, 0xFF + 1)]
    chars = list(printable)
    extra = 0
    for byte in range(256):
        if byte not in printable:
            printable.append(byte)
            chars.append(256 + extra)
            extra += 1
    return dict(zip(printable, map(chr, chars), strict=True))


def _is_letter(char: str) -> bool:
    return unicodedata.category(char).startswith("L")


def _is_number(char: str) -> bool:
    return unicodedata.category(char).startswith("N")


def _contraction_end(text: str, i: int) -> int | None:
    """End of an English contraction ('s, 're, ...; any case) at *i*, or ``None``."""
    if text[i] != "'":
        return None
    rest = text[i + 1 : i + 3].lower()
    for suffix in sorted(_CONTRACTIONS, key=len, reverse=True):
        if rest.startswith(suffix):
            return i + 1 + len(suffix)
    return None


def split_words(text: str) -> list[str]:
    """Split *text* into the pieces the Qwen2 pre-tokenizer pattern gives, in order."""
    words: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        end = _contraction_end(text, i)
        if end is None and (_is_letter(ch) or (ch not in "\r\n" and not _is_number(ch) and _letter_at(text, i + 1))):
            # [^\r\n\p{L}\p{N}]?\p{L}+
            j = i if _is_letter(ch) else i + 1
            while j < n and _is_letter(text[j]):
                j += 1
            end = j
        if end is None and _is_number(ch):
            end = i + 1
        if end is None:
            # ' ?[^\s\p{L}\p{N}]+[\r\n]*'
            j = i + 1 if ch == " " else i
            k = j
            while k < n and not text[k].isspace() and not _is_letter(text[k]) and not _is_number(text[k]):
                k += 1
            if k > j:
                while k < n and text[k] in "\r\n":
                    k += 1
                end = k
        if end is None:
            # whitespace: ' \s*[\r\n]+', then ' \s+(?!\S)', then ' \s+'
            j = i
            while j < n and text[j].isspace():
                j += 1
            last_newline = max(text.rfind("\r", i, j), text.rfind("\n", i, j))
            if last_newline >= 0:
                end = last_newline + 1
            elif j < n and j - i >= 2:
                end = j - 1
            else:
                end = j
        words.append(text[i:end])
        i = end
    return words


def _letter_at(text: str, i: int) -> bool:
    return i < len(text) and _is_letter(text[i])


class QwenTokenizer:
    """Reads a Qwen2 ``tokenizer.json`` and turns text into token ids."""

    def __init__(self, tokenizer_json: Path) -> None:
        data = json.loads(tokenizer_json.read_text(encoding="utf-8"))
        model = data["model"]
        self._vocab: dict[str, int] = model["vocab"]
        merges = model["merges"]
        self._ranks: dict[tuple[str, str], int] = {
            (m[0], m[1]) if isinstance(m, list) else tuple(m.split(" ", 1)): rank  # type: ignore[misc]
            for rank, m in enumerate(merges)
        }
        special = {t["content"]: t["id"] for t in data["added_tokens"]}
        self.pad_id: int = special["<|endoftext|>"]
        self.end_id: int = self.pad_id
        self._cache: dict[str, list[int]] = {}

    def _bpe(self, word: str) -> list[int]:
        cached = self._cache.get(word)
        if cached is not None:
            return cached
        table = _byte_to_char()
        pieces = [table[b] for b in word.encode("utf-8")]
        while len(pieces) > 1:
            best = min((self._ranks.get((a, b), 1 << 60), i) for i, (a, b) in enumerate(itertools.pairwise(pieces)))
            if best[0] == 1 << 60:
                break
            i = best[1]
            pieces[i : i + 2] = [pieces[i] + pieces[i + 1]]
        ids = [self._vocab[p] for p in pieces]
        if len(self._cache) < 4096:
            self._cache[word] = ids
        return ids

    def encode(self, text: str, max_tokens: int) -> list[int]:
        """Token ids of *text* cut to *max_tokens* - 1, then the end token: a long text keeps its end token."""
        ids: list[int] = []
        for word in split_words(unicodedata.normalize("NFC", text)):
            ids.extend(self._bpe(word))
        ids = ids[: max_tokens - 1]
        ids.append(self.end_id)
        return ids

    def encode_batch(self, texts: list[str], max_tokens: int) -> tuple[list[list[int]], list[list[int]]]:
        """Ids and attention masks of *texts*, padded on the left to the longest."""
        rows = [self.encode(t, max_tokens) for t in texts]
        width = max(len(r) for r in rows)
        ids = [[self.pad_id] * (width - len(r)) + r for r in rows]
        masks = [[0] * (width - len(r)) + [1] * len(r) for r in rows]
        return ids, masks
