"""The vibe text side's tokenizer: Qwen2 words, byte-level BPE, end token, left padding."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from nomarr.components.ml.text_search.ml_qwen_tokenizer_comp import QwenTokenizer, split_words


def _tiny_tokenizer(tmp_path: Path) -> QwenTokenizer:
    """Vocabulary of single bytes plus the merges 'h e' -> 'he' and 'he l' -> 'hel'."""
    from nomarr.components.ml.text_search.ml_qwen_tokenizer_comp import _byte_to_char

    vocab = {char: i for i, char in enumerate(_byte_to_char().values())}
    vocab["he"] = len(vocab)
    vocab["hel"] = len(vocab)
    data = {
        "model": {"vocab": vocab, "merges": [["h", "e"], ["he", "l"]]},
        "added_tokens": [{"id": 9999, "content": "<|endoftext|>"}],
    }
    path = tmp_path / "tokenizer.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return QwenTokenizer(path)


@pytest.mark.spec("20261223-060105-the-vibe-text-side-tokenizes-in-plain-python-and-reproduces-the-referenc")
@pytest.mark.proves("The ids equal those of the reference `tokenizers` library for the same text.")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("calm piano", ["calm", " piano"]),
        ("I'm sure it's 42", ["I", "'m", " sure", " it", "'s", " ", "4", "2"]),
        ("don'T", ["don", "'T"]),
        ("a  b", ["a", " ", " b"]),
        ("a \n b", ["a", " \n", " b"]),
        ("end...  ", ["end", "...", "  "]),
        ("x\r\n\r\ny", ["x", "\r\n\r\n", "y"]),
        ("jazz!?", ["jazz", "!?"]),
        ("caf\u00e9 nuit", ["caf\u00e9", " nuit"]),
    ],
)
def test_words_follow_the_qwen2_pattern(text: str, words: list[str]) -> None:
    """Letters, single digits, punctuation runs, contractions and whitespace split as the Qwen2 regex does."""
    assert split_words(text) == words


@pytest.mark.spec("20261223-060105-the-vibe-text-side-tokenizes-in-plain-python-and-reproduces-the-referenc")
@pytest.mark.proves("The ids equal those of the reference `tokenizers` library for the same text.")
@pytest.mark.unit
def test_bpe_merges_in_rank_order_and_the_end_token_is_appended(tmp_path: Path) -> None:
    """'hello' merges h+e then he+l; the template's end token follows."""
    tokenizer = _tiny_tokenizer(tmp_path)
    ids = tokenizer.encode("hello", 256)
    assert ids[0] == tokenizer._vocab["hel"]
    assert ids[-1] == 9999
    assert len(ids) == 4  # hel, l, o, end


@pytest.mark.spec("20261223-060105-the-vibe-text-side-tokenizes-in-plain-python-and-reproduces-the-referenc")
@pytest.mark.proves("The ids equal those of the reference `tokenizers` library for the same text.")
@pytest.mark.unit
def test_an_over_long_text_is_cut_before_the_end_token_so_the_end_token_stays(tmp_path: Path) -> None:
    """The reference (tokenizers, truncation 256) cuts the words and keeps the template's end token."""
    tokenizer = _tiny_tokenizer(tmp_path)
    full = tokenizer.encode("hello", 256)
    assert tokenizer.encode("hello", 2) == [full[0], 9999]
    assert tokenizer.encode("hello", 3) == [*full[:2], 9999]
    assert tokenizer.encode("hello", len(full)) == full
    assert tokenizer.encode("a" * 1000, 256)[-1] == 9999
    assert len(tokenizer.encode("a" * 1000, 256)) == 256


# The model's own tokenizer.json is not in the repository; the image has it under /app/models/vibe.
_REAL_TOKENIZER = Path(os.environ.get("NOMARR_TEST_VIBE_TOKENIZER", "/app/models/vibe/tokenizer.json"))


@pytest.mark.spec("20261223-060105-the-vibe-text-side-tokenizes-in-plain-python-and-reproduces-the-referenc")
@pytest.mark.proves("The ids equal those of the reference `tokenizers` library for the same text.")
@pytest.mark.unit
@pytest.mark.skipif(not _REAL_TOKENIZER.is_file(), reason="the vibe model's tokenizer.json is not on this machine")
@pytest.mark.parametrize("case", ["cjk", "emoji", "english"])
def test_over_long_queries_give_the_reference_ids(case: str) -> None:
    """Prompt plus a 500-character CJK text, emoji, or long English: ids equal the tokenizers library's at 256."""
    reference = json.loads((Path(__file__).parent / "vibe_reference_long_ids.json").read_text(encoding="utf-8"))
    expected = reference["cases"][case]
    ids = QwenTokenizer(_REAL_TOKENIZER).encode(expected["text"], 256)
    assert len(expected["ids"]) == 256
    assert ids == expected["ids"]


@pytest.mark.spec("20261223-060105-the-vibe-text-side-tokenizes-in-plain-python-and-reproduces-the-referenc")
@pytest.mark.proves("The ids equal those of the reference `tokenizers` library for the same text.")
@pytest.mark.unit
def test_a_batch_is_padded_on_the_left(tmp_path: Path) -> None:
    """The shorter text gets pad ids first and a zero attention mask over them."""
    tokenizer = _tiny_tokenizer(tmp_path)
    ids, masks = tokenizer.encode_batch(["hello", "o"], 256)
    assert [len(row) for row in ids] == [4, 4]
    assert ids[1][:2] == [9999, 9999]
    assert masks[1] == [0, 0, 1, 1]
    assert masks[0] == [1, 1, 1, 1]
