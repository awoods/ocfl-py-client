"""Small helpers for working with an OCFL Object Root directory.

An *object root* is the directory identified by the
``0=ocfl_object_1.1`` NAMASTE marker (§3.2). This module centralizes path
lookups used by both the reader and the writer; it does not parse the
inventory.
"""

from __future__ import annotations

from pathlib import Path

from ocfl_client.constants import INVENTORY_FILENAME, OBJECT_NAMASTE_FILENAME
from ocfl_client.digest import sidecar_filename
from ocfl_client.errors import ObjectNotFoundError


def root_inventory_path(object_root: Path) -> Path:
    return object_root / INVENTORY_FILENAME


def root_sidecar_path(object_root: Path, algorithm: str) -> Path:
    return object_root / sidecar_filename(algorithm)


def version_dir(object_root: Path, version: str) -> Path:
    return object_root / version


def version_inventory_path(object_root: Path, version: str) -> Path:
    return version_dir(object_root, version) / INVENTORY_FILENAME


def version_content_dir(
    object_root: Path, version: str, content_dir_name: str
) -> Path:
    return version_dir(object_root, version) / content_dir_name


def ensure_object_root(object_root: Path) -> None:
    """Raise ObjectNotFoundError unless *object_root* looks like an OCFL object."""
    marker = object_root / OBJECT_NAMASTE_FILENAME
    if not marker.is_file():
        raise ObjectNotFoundError(f"not an OCFL object root: {object_root}")
