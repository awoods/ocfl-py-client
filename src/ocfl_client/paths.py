"""Path-safety helpers for logical and content paths (spec §3.5.2, §3.5.3.1).

All OCFL paths use ``/`` as the separator (E035). The spec forbids empty
segments, ``.`` / ``..`` segments, leading/trailing ``/``, and prefix
conflicts between sibling paths in the same scope (E051/E052/E053/E098/
E099/E100/E095/E101).
"""

from __future__ import annotations

import os
from collections.abc import Iterable, Iterator
from pathlib import Path

from ocfl_client.errors import PathError

_FORBIDDEN_ELEMENTS = frozenset({".", ".."})


def _validate(path: str, *, kind: str, codes: tuple[str, str, str]) -> None:
    empty_code, start_end_code, element_code = codes
    if path == "":
        raise PathError(f"empty {kind} path", code=empty_code)
    if path.startswith("/") or path.endswith("/"):
        raise PathError(
            f"{kind} path must not start or end with '/': {path!r}",
            code=start_end_code,
        )
    for element in path.split("/"):
        if element == "":
            raise PathError(
                f"empty element in {kind} path: {path!r}", code=element_code
            )
        if element in _FORBIDDEN_ELEMENTS:
            raise PathError(
                f"forbidden element {element!r} in {kind} path: {path!r}",
                code=element_code,
            )


def validate_logical_path(path: str) -> None:
    """Raise PathError if *path* is not a valid logical path (§3.5.3.1)."""
    _validate(path, kind="logical", codes=("E051", "E053", "E052"))


def validate_content_path(path: str) -> None:
    """Raise PathError if *path* is not a valid content path (§3.5.2)."""
    _validate(path, kind="content", codes=("E098", "E100", "E099"))


def check_no_prefix_conflict(paths: Iterable[str]) -> None:
    """Raise PathError when any path is a directory prefix of another.

    This is the uniqueness-plus-non-conflict rule shared between logical
    (E095) and content (E101) paths.
    """
    sorted_paths = sorted(paths)
    for i, earlier in enumerate(sorted_paths):
        for later in sorted_paths[i + 1 :]:
            if later == earlier:
                raise PathError(f"duplicate path: {earlier!r}", code="E095")
            if later.startswith(earlier + "/"):
                raise PathError(
                    f"path {earlier!r} is a prefix of {later!r}",
                    code="E095",
                )
            # sorted_paths is lexically ordered; once later no longer
            # starts with earlier, no later path will.
            if not later.startswith(earlier):
                break


def walk_source(source_dir: Path) -> Iterator[tuple[str, Path]]:
    """Yield ``(logical_path, absolute_path)`` for every file under *source_dir*.

    Empty directories are implicitly ignored (implementation-notes §2.1.4).
    Symlinks and other non-regular files are skipped; E090 forbids them in
    OCFL storage hierarchies.
    """
    source_dir = source_dir.resolve()
    if not source_dir.is_dir():
        raise PathError(f"not a directory: {source_dir}")
    for dirpath, _dirnames, filenames in os.walk(source_dir):
        for name in filenames:
            abs_path = Path(dirpath) / name
            if not abs_path.is_file() or abs_path.is_symlink():
                continue
            rel = abs_path.relative_to(source_dir)
            logical = "/".join(rel.parts)
            validate_logical_path(logical)
            yield logical, abs_path
