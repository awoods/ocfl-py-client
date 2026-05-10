"""OCFL Storage Root — initialization, opening, and object id resolution."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from ocfl_client.constants import OCFL_SPEC_VERSION
from ocfl_client.errors import StorageError
from ocfl_client.namaste import detect, write_root_marker
from ocfl_client.storage.layout import Ntuple007, StorageLayout, default_layout

OCFL_LAYOUT_FILENAME = "ocfl_layout.json"


@dataclass(frozen=True)
class StorageRoot:
    """A handle on an initialized OCFL Storage Root."""

    path: Path
    layout: StorageLayout

    # --- construction ---------------------------------------------------

    @classmethod
    def open_or_init(
        cls, path: Path, layout: StorageLayout | None = None
    ) -> StorageRoot:
        """Open an existing storage root, or initialize a new one at *path*.

        - If *path* already contains an OCFL storage root conformance
          marker, load the existing layout. *layout* is ignored unless
          nothing exists yet.
        - If *path* is an empty directory (or does not exist), create it
          and lay down conformance + layout metadata.
        """
        path = path.resolve()
        if path.exists():
            if path.is_file():
                raise StorageError(f"path exists but is not a directory: {path}")
            kind = detect(path)
            if kind == "root":
                return cls(path=path, layout=_read_layout(path))
            if kind is not None:
                raise StorageError(
                    f"directory {path} is an OCFL {kind}, not a storage root"
                )
            if any(path.iterdir()):
                raise StorageError(
                    f"directory {path} is not empty and not an OCFL root"
                )
        # Create.
        path.mkdir(parents=True, exist_ok=True)
        chosen = layout or default_layout()
        _initialize(path, chosen)
        return cls(path=path, layout=chosen)

    @classmethod
    def open(cls, path: Path) -> StorageRoot:
        """Open an existing storage root, erroring if it is not one."""
        path = path.resolve()
        kind = detect(path)
        if kind != "root":
            raise StorageError(f"{path} is not an OCFL storage root")
        return cls(path=path, layout=_read_layout(path))

    # --- operations -----------------------------------------------------

    def resolve(self, object_id: str) -> Path:
        """Return the (possibly non-existent) object root path for *object_id*."""
        return self.path / self.layout.object_path(object_id)

    def exists(self, object_id: str) -> bool:
        p = self.resolve(object_id)
        return p.is_dir() and detect(p) == "object"


# --- internals ---------------------------------------------------------


def _initialize(path: Path, layout: StorageLayout) -> None:
    write_root_marker(path)
    (path / OCFL_LAYOUT_FILENAME).write_text(
        json.dumps(
            {
                "extension": layout.extension_name,
                "description": (
                    f"OCFL {OCFL_SPEC_VERSION} storage root using "
                    f"{layout.extension_name}"
                ),
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    layout.write_config(path)


def _read_layout(path: Path) -> StorageLayout:
    layout_path = path / OCFL_LAYOUT_FILENAME
    if not layout_path.is_file():
        # Spec allows storage roots without ocfl_layout.json; fall back to
        # the library default.
        return default_layout()
    try:
        data = json.loads(layout_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise StorageError(
            f"{OCFL_LAYOUT_FILENAME} is not valid JSON", code="E070"
        ) from exc
    ext = data.get("extension")
    if ext != "0007-n-tuple-omit-prefix-storage-layout":
        raise StorageError(
            f"unsupported storage layout extension: {ext!r}. "
            "Only 0007-n-tuple-omit-prefix-storage-layout is implemented."
        )
    return _load_0007_config(path)


def _load_0007_config(root: Path) -> Ntuple007:
    cfg_path = (
        root
        / "extensions"
        / "0007-n-tuple-omit-prefix-storage-layout"
        / "config.json"
    )
    if not cfg_path.is_file():
        return Ntuple007()
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    return Ntuple007(
        delimiter=data.get("delimiter", ":"),
        tuple_size=int(data.get("tupleSize", 3)),
        number_of_tuples=int(data.get("numberOfTuples", 3)),
        zero_padding=data.get("zeroPadding", "left"),
        reverse_object_root=bool(data.get("reverseObjectRoot", False)),
    )
