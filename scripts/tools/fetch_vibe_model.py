#!/usr/bin/env python3
"""Fetch text search's model (vibe-embed v1.2) from Hugging Face into a models directory.

Usage: fetch_vibe_model.py <models-dir>      (files land in <models-dir>/vibe/)

The dockerfile's ``vibe-model`` stage runs this; in a checkout, run it once to try text search
(the folder is git-ignored). It needs only the standard library. Every file comes from one pinned
revision and must match its SHA-256, or the script fails: a changed or damaged file never reaches an
image. A download that fails for any reason (hash, network, timeout) leaves no partial ``.part`` file;
files already verified stay and are not fetched again on the next run.

When every file is in place the script writes ``manifest.json`` (the revision and each file's SHA-256).
Nomarr names the model version from it, so a replaced model file is a new version. The manifest is
removed first, so a half-fetched folder has none and Nomarr treats the model as not installed.

Order of work in a checkout: run this, then ``build_vibe_graph.py`` (it rewrites the audio graph so it
runs on the GPU and adds ``audio_graph`` to the manifest). A folder that has been through the build
is left alone: when its manifest has ``audio_graph`` and otherwise equals what this script would write,
nothing is fetched (the rewritten audio file no longer matches its hash, and fetching it again would
undo the build). If the pin has moved, the manifest differs, so the folder is fetched afresh and needs
the build again. To start over, delete the folder.

Model: https://huggingface.co/Divi19/vibe-embed  (files Apache-2.0; EfficientAT code MIT;
text side Qwen3-Embedding-0.6B, Apache-2.0; trained on CC0, CC BY and public-domain music,
credited in CREDITS.csv, which is fetched too).
"""

from __future__ import annotations

import hashlib
import json
import sys
import urllib.request
from pathlib import Path

REPOSITORY = "Divi19/vibe-embed"
REVISION = "8732fc14f199cd3a55b373ea3891b98fc177522e"

# (path in the repository, name in the vibe folder, SHA-256)
FILES: tuple[tuple[str, str, str], ...] = (
    (
        "mn20_as/audio_encoder.onnx",
        "audio_encoder.onnx",
        "d8d1043e319af592844bfba51d7e1a346cff679a90a909ccd643ca3e81cae026",
    ),
    (
        "text/text_encoder_int8.onnx",
        "text_encoder_int8.onnx",
        "db2004b55ccd51f2ad3a8a18b997ef41611943480b026e73a5f6d8f44051183e",
    ),
    (
        "text/text_encoder_int8.onnx.data",
        "text_encoder_int8.onnx.data",
        "2b1eb67d7d49bd7fabcd01fb6f84bc53f9222af3ed17e5ff41f258fdcb14c04b",
    ),
    (
        "text/tokenizer/tokenizer.json",
        "tokenizer.json",
        "d64aeef96961b86f38a6b6044489fcfaad27796eda19d4ae9491294615a33bf0",
    ),
    ("config.json", "config.json", "77dbdcb15c8f312e59195335abf1cfee64211a64420dfa2b60166baf2b68225e"),
    ("parity.json", "parity.json", "f57063b8de2f5dc5af9513205597ece4e2288907142b91d90ae28ffdb9525d05"),
    ("LICENSE", "LICENSE", "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"),
    ("CREDITS.csv", "CREDITS.csv", "7e24692061946a8c8283c45794edf04d6568204364b017ac7351e934b315381e"),
)


MANIFEST = "manifest.json"


def _manifest() -> str:
    files = {name: sha for _, name, sha in FILES}
    return json.dumps({"repository": REPOSITORY, "revision": REVISION, "files": files}, indent=2, sort_keys=True) + "\n"


def _is_built(folder: Path) -> bool:
    """True when ``build_vibe_graph.py`` has finished on this folder for the pinned files."""
    try:
        manifest = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
    except OSError, ValueError:
        return False
    return (
        isinstance(manifest, dict)
        and "audio_graph" in manifest
        and ({k: v for k, v in manifest.items() if k != "audio_graph"} == json.loads(_manifest()))
    )


def _fetch(remote: str, target: Path, expected: str) -> None:
    url = f"https://huggingface.co/{REPOSITORY}/resolve/{REVISION}/{remote}"
    digest = hashlib.sha256()
    part = target.with_suffix(target.suffix + ".part")
    try:
        with urllib.request.urlopen(url, timeout=120) as response, part.open("wb") as out:
            while chunk := response.read(1 << 22):
                digest.update(chunk)
                out.write(chunk)
        if digest.hexdigest() != expected:
            msg = f"{remote}: SHA-256 {digest.hexdigest()} is not the expected {expected}"
            raise SystemExit(msg)
        part.replace(target)
    except BaseException:
        part.unlink(missing_ok=True)
        raise


def main(argv: list[str]) -> None:
    if len(argv) != 2:
        raise SystemExit(__doc__)
    folder = Path(argv[1]) / "vibe"
    folder.mkdir(parents=True, exist_ok=True)
    if _is_built(folder):
        print(f"{folder} is already built; delete it to fetch again")
        return
    (folder / MANIFEST).unlink(missing_ok=True)
    for remote, name, expected in FILES:
        target = folder / name
        if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == expected:
            continue
        print(f"fetching {remote}", flush=True)
        _fetch(remote, target, expected)
    manifest = folder / (MANIFEST + ".part")
    manifest.write_text(_manifest(), encoding="utf-8")
    manifest.replace(folder / MANIFEST)


if __name__ == "__main__":
    main(sys.argv)
