"""Public façade for the OCFL client library.

The CLI and any downstream callers should import ``Client`` from here and
never reach into submodules. Internals below this layer are expected to
be refactored.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from ocfl_client.constants import DEFAULT_DIGEST_ALGORITHM
from ocfl_client.errors import ObjectExistsError, ObjectNotFoundError

if TYPE_CHECKING:
    from ocfl_client.storage.layout import StorageLayout


@dataclass(frozen=True, slots=True)
class User:
    """Agent that created a version (inventory §3.5.3.1)."""

    name: str
    address: str | None = None


@dataclass(frozen=True, slots=True)
class VersionInfo:
    """Summary of a version produced by a write operation."""

    object_id: str
    version: str
    file_count: int


@dataclass(frozen=True, slots=True)
class FileEntry:
    """One entry in the resolved logical state of a version."""

    logical_path: str
    digest: str
    content_path: str


class Client:
    """High-level operations against an OCFL Storage Root."""

    def __init__(self, root: Path, layout: StorageLayout | None = None) -> None:
        from ocfl_client.storage.root import StorageRoot

        self._storage = StorageRoot.open_or_init(Path(root), layout=layout)

    # --- operations ------------------------------------------------------

    def create(
        self,
        object_id: str,
        source_dir: Path,
        *,
        message: str | None = None,
        user: User | None = None,
        digest: str = DEFAULT_DIGEST_ALGORITHM,
        dedup: bool = True,
    ) -> VersionInfo:
        from ocfl_client.object.writer import ObjectWriter

        object_root = self._storage.resolve(object_id)
        if object_root.exists():
            raise ObjectExistsError(
                f"object {object_id!r} already exists at {object_root}"
            )
        writer = ObjectWriter(object_root)
        return writer.create(
            object_id=object_id,
            source_dir=Path(source_dir),
            message=message,
            user=user,
            digest_algorithm=digest,
            dedup=dedup,
        )

    def update(
        self,
        object_id: str,
        source_dir: Path,
        *,
        message: str | None = None,
        user: User | None = None,
    ) -> VersionInfo:
        from ocfl_client.object.writer import ObjectWriter

        object_root = self._require_existing(object_id)
        writer = ObjectWriter(object_root)
        return writer.update_replace(
            source_dir=Path(source_dir), message=message, user=user
        )

    def add(
        self,
        object_id: str,
        files: list[tuple[str, Path]],
        *,
        message: str | None = None,
        user: User | None = None,
    ) -> VersionInfo:
        from ocfl_client.object.writer import ObjectWriter

        object_root = self._require_existing(object_id)
        writer = ObjectWriter(object_root)
        return writer.update_add(files=files, message=message, user=user)

    def list(self, object_id: str, version: str | None = None) -> list[FileEntry]:
        from ocfl_client.object.reader import ObjectReader

        object_root = self._require_existing(object_id)
        reader = ObjectReader(object_root)
        return reader.list(version)

    # --- internals -------------------------------------------------------

    def _require_existing(self, object_id: str) -> Path:
        object_root = self._storage.resolve(object_id)
        if not object_root.exists():
            raise ObjectNotFoundError(
                f"no object with id {object_id!r} at {object_root}"
            )
        return object_root
