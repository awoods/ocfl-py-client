"""Storage layout extensions — maps object identifiers to storage paths.

The MVP ships only the 0007 N-Tuple Omit Prefix layout behind a
`StorageLayout` protocol, so additional layouts (0002, 0004, ...) can be
added without touching callers.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Literal, Protocol, runtime_checkable

from ocfl_client.errors import StorageError

ZeroPadding = Literal["left", "right"]


@runtime_checkable
class StorageLayout(Protocol):
    """Maps OCFL object identifiers to storage paths below the root."""

    extension_name: str

    def object_path(self, object_id: str) -> PurePosixPath:
        """Return the object root path relative to the storage root."""
        ...

    def write_config(self, root: Path) -> None:
        """Persist this layout's configuration under ``extensions/<name>/``."""
        ...


@dataclass(frozen=True)
class Ntuple007:
    """0007-n-tuple-omit-prefix-storage-layout.

    Algorithm per the extension:
      1. Remove the prefix (everything left of the right-most delimiter).
      2. Zero-pad (left or right) to ``tuple_size * number_of_tuples``.
      3. Optionally reverse the padded id.
      4. Split into N fixed-size tuples for the directory hierarchy.
      5. Append the prefix-omitted, unreversed, unpadded id as the leaf.
    """

    delimiter: str = ":"
    tuple_size: int = 3
    number_of_tuples: int = 3
    zero_padding: ZeroPadding = "left"
    reverse_object_root: bool = False

    extension_name: str = "0007-n-tuple-omit-prefix-storage-layout"

    # --- validation -----------------------------------------------------

    def __post_init__(self) -> None:
        if self.delimiter == "":
            raise StorageError("0007 delimiter must not be empty")
        if not 1 <= self.tuple_size <= 32:
            raise StorageError("0007 tupleSize must be between 1 and 32")
        if not 1 <= self.number_of_tuples <= 32:
            raise StorageError("0007 numberOfTuples must be between 1 and 32")
        if self.zero_padding not in {"left", "right"}:
            raise StorageError("0007 zeroPadding must be 'left' or 'right'")

    # --- API ------------------------------------------------------------

    def object_path(self, object_id: str) -> PurePosixPath:
        leaf = self._strip_prefix(object_id)
        if not leaf:
            raise StorageError(
                f"object id {object_id!r} yields empty path after removing "
                f"prefix on delimiter {self.delimiter!r}"
            )
        # Step 2: pad.
        target = self.tuple_size * self.number_of_tuples
        padded = (
            leaf.rjust(target, "0")
            if self.zero_padding == "left"
            else leaf.ljust(target, "0")
        )
        # If leaf is longer than target we still split the first target chars
        # into tuples (extension leaves this under-specified; we truncate the
        # tuple source but keep the full leaf as the final directory).
        tuple_source = padded[:target]
        if self.reverse_object_root:
            tuple_source = tuple_source[::-1]
        parts = [
            tuple_source[i * self.tuple_size : (i + 1) * self.tuple_size]
            for i in range(self.number_of_tuples)
        ]
        return PurePosixPath(*parts, leaf)

    def write_config(self, root: Path) -> None:
        cfg_dir = root / "extensions" / self.extension_name
        cfg_dir.mkdir(parents=True, exist_ok=True)
        (cfg_dir / "config.json").write_text(
            json.dumps(self._config_payload(), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

    # --- internals ------------------------------------------------------

    def _strip_prefix(self, object_id: str) -> str:
        """Return the id with everything left of (and including) the
        right-most occurrence of ``delimiter`` removed."""
        idx = object_id.rfind(self.delimiter)
        if idx == -1:
            return object_id
        tail = object_id[idx + len(self.delimiter) :]
        if tail == "":
            raise StorageError(
                f"delimiter {self.delimiter!r} is at the end of object id "
                f"{object_id!r}"
            )
        return tail

    def _config_payload(self) -> dict[str, object]:
        return {
            "extensionName": self.extension_name,
            "delimiter": self.delimiter,
            "tupleSize": self.tuple_size,
            "numberOfTuples": self.number_of_tuples,
            "zeroPadding": self.zero_padding,
            "reverseObjectRoot": self.reverse_object_root,
        }


def default_layout() -> Ntuple007:
    """Return the library's default layout instance."""
    return Ntuple007()
