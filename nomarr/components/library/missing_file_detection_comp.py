"""Missing file detection component.

Identifies library files that no longer exist on disk using folder-aware
comparison.  Files in skipped (cached) folders are assumed present.
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)
