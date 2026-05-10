"""OCFL Inventory model — pydantic v2 representation of inventory.json.

Implements the structure defined in spec §3.5 and its path-safety rules
(E051–E053, E095, E098–E101). Reads and writes are canonical: UTF-8,
two-space indent, sorted keys — so inventories round-trip byte-identical
unless content changes.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ocfl_client.constants import (
    DEFAULT_CONTENT_DIR,
    INVENTORY_FILENAME,
    INVENTORY_TYPE,
    SUPPORTED_CONTENT_DIGESTS,
)
from ocfl_client.errors import InventoryError
from ocfl_client.paths import (
    check_no_prefix_conflict,
    validate_content_path,
    validate_logical_path,
)


class User(BaseModel):
    """Version author (spec §3.5.3.1)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    address: str | None = None

    @field_validator("name")
    @classmethod
    def _name_nonempty(cls, v: str) -> str:
        if not v:
            raise InventoryError("user name must not be empty", code="E054")
        return v


class Version(BaseModel):
    """One version block (spec §3.5.3.1)."""

    model_config = ConfigDict(extra="forbid")

    created: str
    state: dict[str, list[str]] = Field(default_factory=dict)
    message: str | None = None
    user: User | None = None

    @field_validator("created")
    @classmethod
    def _created_rfc3339(cls, v: str) -> str:
        # Accept anything that fromisoformat can parse with a tz, including 'Z'.
        candidate = v.replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(candidate)
        except ValueError as exc:
            raise InventoryError(
                f"'created' must be RFC 3339: {v!r}", code="E049"
            ) from exc
        if dt.tzinfo is None:
            raise InventoryError(
                f"'created' must include a timezone offset or 'Z': {v!r}",
                code="E049",
            )
        return v

    @model_validator(mode="after")
    def _validate_state_paths(self) -> Version:
        logicals: list[str] = []
        for digest, paths in self.state.items():
            if not digest:
                raise InventoryError("empty digest key in state", code="E050")
            for p in paths:
                validate_logical_path(p)
                logicals.append(p)
        check_no_prefix_conflict(logicals)
        return self


class Inventory(BaseModel):
    """An OCFL Inventory document (spec §3.5)."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    id: str
    type: str = INVENTORY_TYPE
    digest_algorithm: str = Field(alias="digestAlgorithm")
    head: str
    content_directory: str | None = Field(default=None, alias="contentDirectory")
    manifest: dict[str, list[str]] = Field(default_factory=dict)
    versions: dict[str, Version] = Field(default_factory=dict)
    fixity: dict[str, dict[str, list[str]]] | None = None

    # --- field validators ------------------------------------------------

    @field_validator("id")
    @classmethod
    def _id_nonempty(cls, v: str) -> str:
        if not v:
            raise InventoryError("inventory.id must not be empty", code="E037")
        return v

    @field_validator("digest_algorithm")
    @classmethod
    def _algorithm_supported(cls, v: str) -> str:
        if v not in SUPPORTED_CONTENT_DIGESTS:
            raise InventoryError(
                f"unsupported digestAlgorithm: {v!r}", code="E025"
            )
        return v

    @field_validator("content_directory")
    @classmethod
    def _content_directory_valid(cls, v: str | None) -> str | None:
        if v is None:
            return None
        if "/" in v:
            raise InventoryError(
                f"contentDirectory must not contain '/': {v!r}", code="E017"
            )
        if v in {".", ".."}:
            raise InventoryError(
                f"contentDirectory must not be '.' or '..': {v!r}", code="E018"
            )
        return v

    # --- cross-field validators -----------------------------------------

    @model_validator(mode="after")
    def _validate_manifest_paths(self) -> Inventory:
        content_paths: list[str] = []
        for digest, paths in self.manifest.items():
            if not digest:
                raise InventoryError("empty digest key in manifest", code="E107")
            for p in paths:
                validate_content_path(p)
                content_paths.append(p)
        check_no_prefix_conflict(content_paths)
        return self

    @model_validator(mode="after")
    def _validate_head(self) -> Inventory:
        if self.head not in self.versions:
            raise InventoryError(
                f"head {self.head!r} not present in versions", code="E040"
            )
        return self

    @model_validator(mode="after")
    def _validate_state_references_manifest(self) -> Inventory:
        manifest_digests = {d.lower() for d in self.manifest}
        for vname, version in self.versions.items():
            for digest in version.state:
                if digest.lower() not in manifest_digests:
                    raise InventoryError(
                        f"version {vname!r} state digest {digest!r} "
                        "not present in manifest",
                        code="E050",
                    )
        return self

    # --- helpers --------------------------------------------------------

    @property
    def content_dir_name(self) -> str:
        return self.content_directory or DEFAULT_CONTENT_DIR

    def version_names(self) -> list[str]:
        """Return version names ordered v1, v2, ... by numeric value."""
        return sorted(self.versions, key=_version_sort_key)

    def logical_state(self, version: str | None = None) -> dict[str, str]:
        """Return ``{logical_path: digest}`` for *version* (default HEAD)."""
        v = version or self.head
        if v not in self.versions:
            raise InventoryError(f"unknown version: {v!r}")
        out: dict[str, str] = {}
        for digest, paths in self.versions[v].state.items():
            for p in paths:
                out[p] = digest
        return out

    def resolve_content(self, digest: str) -> str | None:
        """Return the first manifest content-path for *digest*, or None."""
        paths = self.manifest.get(digest)
        if paths:
            return paths[0]
        # Case-insensitive lookup for hex digests.
        lower = digest.lower()
        for k, v in self.manifest.items():
            if k.lower() == lower and v:
                return v[0]
        return None

    def iter_manifest(self) -> Iterator[tuple[str, str]]:
        """Yield ``(digest, content_path)`` for every manifest entry."""
        for digest, paths in self.manifest.items():
            for p in paths:
                yield digest, p

    # --- I/O ------------------------------------------------------------

    @classmethod
    def from_json(cls, path: Path) -> Inventory:
        """Load an Inventory from ``inventory.json``."""
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise InventoryError(
                f"inventory is not valid JSON: {path}", code="E033"
            ) from exc
        return cls.model_validate(data)

    def to_json(self, path: Path) -> None:
        """Write this inventory to *path* in canonical form."""
        data = self.model_dump(by_alias=True, exclude_none=True)
        path.write_text(
            json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    def write_to_dir(self, directory: Path) -> Path:
        """Write ``inventory.json`` into *directory* and return its path."""
        target = directory / INVENTORY_FILENAME
        self.to_json(target)
        return target


def _version_sort_key(name: str) -> int:
    if not name.startswith("v"):
        raise InventoryError(
            f"version name must start with 'v': {name!r}", code="E104"
        )
    try:
        return int(name[1:])
    except ValueError as exc:
        raise InventoryError(
            f"version name has non-numeric suffix: {name!r}", code="E105"
        ) from exc
