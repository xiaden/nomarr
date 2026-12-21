"""Remove orphaned entities from the metadata graph."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nomarr.cli_bootstrap import get_metadata_service
from nomarr.interfaces.cli.cli_ui import InfoPanel, print_error

if TYPE_CHECKING:
    import argparse


def cmd_cleanup(_args: argparse.Namespace) -> int:
    """Delete tag definitions no song uses. Runs standalone without the app running."""
    # Get standalone service instance (no running Application required)
    service = get_metadata_service()

    try:
        result = service.cleanup_orphaned_entities()
        if result["deleted_count"]:
            InfoPanel.show(
                "Tag Cleanup Complete", f"[bold]Deleted:[/bold] {result['deleted_count']} unused tags", "green"
            )
        else:
            print_error("No unused tags found")
        return 0
    except Exception as e:
        print_error(f"Error during cleanup: {e}")
        return 1
