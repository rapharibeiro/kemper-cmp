"""MCP integration for the local rig catalog and optional batch editor."""

from .batch import Batch
from .preview import preview
from .reader import read_rig_snapshot
from .recovery import Journal
from .rig_catalog import RigCatalog

CATALOG_TOOLS = {"capture_current_rig", "list_catalog_rigs", "get_catalog_rig", "get_active_backup"}


def register_workflow(server, args, lock):
    journal = Journal()
    catalog = RigCatalog(journal)

    @server.tool()
    def list_catalog_rigs(query: str = "", limit: int = 20, offset: int = 0) -> dict[str, object]:
        """Search saved local versions only by rig, label, model and active effects."""
        return catalog.search(query, limit, offset)

    @server.tool()
    def get_catalog_rig(capture_id: str) -> dict[str, object]:
        """Return a historical local capture, never a live reading."""
        return catalog.get(capture_id)

    @server.tool()
    def capture_current_rig(label: str = "") -> dict[str, object]:
        """Save a complete snapshot in local SQLite. No hardware writes or slot changes."""
        with lock:
            snapshot = read_rig_snapshot(args.input, args.output, args.timeout)
            return catalog.capture(snapshot, label)

    @server.tool()
    def get_active_backup() -> dict[str, object]:
        """Return the local outstanding batch and recovery ID, if any."""
        return {"backup": journal.active()}

    if not args.allow_controlled:
        return None
    batch = Batch(args, journal)

    @server.tool()
    def prepare_custom_edit(changes: dict[str, object], accept_approximate: bool = False) -> dict[str, object]:
        """Create a fresh hardware preview for existing controls. Review it before applying."""
        with lock:
            batch.pending.clear()
            result = preview(changes, args)
            return {"preview": result, "token": batch.stage(result, accept_approximate)}

    @server.tool()
    def apply_custom_edit(token: str) -> dict[str, object]:
        """Request macOS approval for the staged temporary batch and verify readback."""
        with lock:
            return batch.apply(token)

    @server.tool()
    def verify_custom_edit(backup_id: str) -> dict[str, object]:
        """Compare live readings with the outstanding batch targets."""
        with lock:
            return batch.verify(backup_id)

    @server.tool()
    def restore_custom_edit(backup_id: str) -> dict[str, object]:
        """Request local approval to revert the outstanding batch's touched controls."""
        with lock:
            return batch.restore(backup_id)

    return batch
