"""Remove orphaned entities from the metadata graph."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nomarr.cli_bootstrap import get_metadata_service
from nomarr.interfaces.cli.cli_ui import InfoPanel, print_error

if TYPE_CHECKING:
    import argparse


def format_cleanup_counts(result: dict[str, int]) -> str:
    """One line per count, zeros included."""
    return "\n".join(f"[bold]{name}:[/bold] {count}" for name, count in result.items())


def cmd_cleanup(_args: argparse.Namespace) -> int:
    """Delete tag definitions no song uses. Runs standalone without the app running."""
    # Get standalone service instance (no running Application required)
    service = get_metadata_service()

    try:
        result = service.cleanup_orphaned_entities()
        InfoPanel.show("Tag Cleanup Complete", format_cleanup_counts(result), "green")
        return 0
    except Exception as e:
        print_error(f"Error during cleanup: {e}")
        return 1
