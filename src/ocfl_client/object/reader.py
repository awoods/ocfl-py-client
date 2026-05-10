"""Read-only access to an OCFL Object."""

from __future__ import annotations

from pathlib import Path

from ocfl_client.client import FileEntry
from ocfl_client.errors import InventoryError
from ocfl_client.inventory import Inventory
from ocfl_client.object.object_root import ensure_object_root, root_inventory_path


class ObjectReader:
    """Load and query the current inventory of an OCFL object."""

    def __init__(self, object_root: Path) -> None:
        ensure_object_root(object_root)
        self.object_root = object_root
        self.inventory = Inventory.from_json(root_inventory_path(object_root))

    @property
    def head(self) -> str:
        return self.inventory.head

    def versions(self) -> list[str]:
        return self.inventory.version_names()

    def list(self, version: str | None = None) -> list[FileEntry]:
        """Return the logical state of *version* (default HEAD) as FileEntries."""
        v = version or self.inventory.head
        if v not in self.inventory.versions:
            raise InventoryError(f"unknown version: {v!r}")
        out: list[FileEntry] = []
        for logical, digest in sorted(self.inventory.logical_state(v).items()):
            content = self.inventory.resolve_content(digest)
            if content is None:
                raise InventoryError(
                    f"state digest {digest!r} has no manifest entry",
                    code="E050",
                )
            out.append(
                FileEntry(
                    logical_path=logical,
                    digest=digest,
                    content_path=content,
                )
            )
        return out
