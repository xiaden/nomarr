"""MkDocs hook: a link from docs/ to a file that is not a page of the website goes to that file on GitHub."""

from __future__ import annotations

import posixpath
import re
from pathlib import Path
from typing import Any

_LINK = re.compile(r"(\]\()((?!https?:|mailto:|#|/)[^)\s#]+)(#[^)\s]*)?(\))")


def on_page_markdown(markdown: str, *, page: Any, config: Any, files: Any) -> str:
    """Point links that leave the website at the repository; a link to nothing at all still fails the strict build."""
    root = Path(config["config_file_path"]).parent
    folder = posixpath.dirname(posixpath.join("docs", page.file.src_uri))

    def to_repository(match: re.Match[str]) -> str:
        target = posixpath.normpath(posixpath.join(folder, match[2]))
        on_site = files.get_file_from_path(target.removeprefix("docs/")) if target.startswith("docs/") else None
        if (on_site is not None and not on_site.inclusion.is_excluded()) or not (root / target).exists():
            return match[0]
        kind = "tree" if (root / target).is_dir() else "blob"
        return f"{match[1]}{config['repo_url']}/{kind}/develop/{target}{match[3] or ''}{match[4]}"

    return _LINK.sub(to_repository, markdown)
