"""NAMASTE conformance-declaration handling (spec §3.2, §4.2)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from ocfl_client.constants import (
    OBJECT_NAMASTE_CONTENT,
    OBJECT_NAMASTE_FILENAME,
    ROOT_NAMASTE_CONTENT,
    ROOT_NAMASTE_FILENAME,
)
from ocfl_client.errors import StorageError

NamasteKind = Literal["object", "root"]


def write_object_marker(directory: Path) -> Path:
    """Write the OCFL object conformance file (§3.2)."""
    path = directory / OBJECT_NAMASTE_FILENAME
    path.write_text(OBJECT_NAMASTE_CONTENT, encoding="utf-8")
    return path


def write_root_marker(directory: Path) -> Path:
    """Write the OCFL storage root conformance file (§4.2)."""
    path = directory / ROOT_NAMASTE_FILENAME
    path.write_text(ROOT_NAMASTE_CONTENT, encoding="utf-8")
    return path


def detect(directory: Path) -> NamasteKind | None:
    """Identify the kind of OCFL marker in *directory*.

    Returns ``"object"``, ``"root"``, or ``None``. Raises if multiple
    conflicting markers exist (E003/E076).
    """
    if not directory.is_dir():
        return None
    markers = [p.name for p in directory.iterdir() if p.name.startswith("0=")]
    if not markers:
        return None
    if len(markers) > 1:
        raise StorageError(
            f"multiple NAMASTE declarations in {directory}: {markers!r}",
            code="E003",
        )
    (marker,) = markers
    if marker == OBJECT_NAMASTE_FILENAME:
        return "object"
    if marker == ROOT_NAMASTE_FILENAME:
        return "root"
    raise StorageError(
        f"unrecognised NAMASTE declaration in {directory}: {marker!r}"
    )
