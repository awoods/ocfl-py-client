"""Build new OCFL object versions using the staged-promotion pattern.

The write flow mirrors the operational logic in implementation-notes §3.7:

1. Assemble the next version (``vN``) in a *staging directory* that sits
   inside the object root but is ignored by readers because the top-level
   inventory does not reference it.
2. Copy new bitstreams, compute digests, build the new inventory and its
   sidecar inside the staging directory.
3. Rename the staging directory to its real ``vN`` name — atomic on POSIX
   filesystems for same-device renames.
4. Publish the new top-level ``inventory.json`` via ``tmp_inventory.json``
   so readers see either the old or new state, never a partial write.

Any ``_staging_*`` directory or ``tmp_inventory.json`` left behind by a
previous failed run is swept before a new write begins.
"""

from __future__ import annotations

import secrets
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from ocfl_client.constants import (
    DEFAULT_CONTENT_DIR,
    INVENTORY_FILENAME,
    INVENTORY_TYPE,
    STAGING_DIR_PREFIX,
    SUPPORTED_CONTENT_DIGESTS,
    TMP_INVENTORY_FILENAME,
)
from ocfl_client.digest import digest_file, sidecar_filename, write_sidecar
from ocfl_client.errors import OcflError, VersionError
from ocfl_client.inventory import Inventory, Version
from ocfl_client.inventory import User as InvUser
from ocfl_client.namaste import write_object_marker
from ocfl_client.object.object_root import (
    ensure_object_root,
    root_inventory_path,
    version_dir,
    version_inventory_path,
)
from ocfl_client.paths import (
    check_no_prefix_conflict,
    validate_logical_path,
    walk_source,
)

if TYPE_CHECKING:
    from ocfl_client.client import User, VersionInfo


@dataclass(frozen=True, slots=True)
class _PreparedFile:
    """A file resolved against the target inventory for a new version."""

    logical_path: str
    digest: str
    source: Path  # absolute path to the source bitstream
    content_path: str  # will be written in the new version's content dir
    is_new_content: bool  # True if bytes must be copied into the version


class ObjectWriter:
    """Create new versions of a single OCFL object."""

    def __init__(self, object_root: Path) -> None:
        self.object_root = object_root

    # --- public operations ----------------------------------------------

    def create(
        self,
        *,
        object_id: str,
        source_dir: Path,
        message: str | None,
        user: User | None,
        digest_algorithm: str,
        dedup: bool,
    ) -> VersionInfo:
        if digest_algorithm not in SUPPORTED_CONTENT_DIGESTS:
            raise OcflError(
                f"unsupported digest algorithm for content: {digest_algorithm!r}"
            )
        if self.object_root.exists() and any(self.object_root.iterdir()):
            raise OcflError(
                f"object root {self.object_root} is not empty"
            )
        self.object_root.mkdir(parents=True, exist_ok=True)
        write_object_marker(self.object_root)

        new_files = [
            (logical, path)
            for logical, path in walk_source(source_dir)
        ]
        return self._build_version(
            new_logical_state_from=new_files,
            prior_inventory=None,
            object_id=object_id,
            message=message,
            user=user,
            digest_algorithm=digest_algorithm,
            dedup=dedup,
        )

    def update_replace(
        self,
        *,
        source_dir: Path,
        message: str | None,
        user: User | None,
    ) -> VersionInfo:
        """Produce a new version whose logical state equals *source_dir*."""
        ensure_object_root(self.object_root)
        prior = Inventory.from_json(root_inventory_path(self.object_root))
        new_files = [
            (logical, path) for logical, path in walk_source(source_dir)
        ]
        return self._build_version(
            new_logical_state_from=new_files,
            prior_inventory=prior,
            object_id=prior.id,
            message=message,
            user=user,
            digest_algorithm=prior.digest_algorithm,
            dedup=True,
        )

    def update_add(
        self,
        *,
        files: list[tuple[str, Path]],
        message: str | None,
        user: User | None,
    ) -> VersionInfo:
        """Overlay *files* onto the current logical state."""
        ensure_object_root(self.object_root)
        prior = Inventory.from_json(root_inventory_path(self.object_root))

        # Start from current HEAD state, expressed as (logical, source)
        # tuples — we need source paths to stage content that may not yet
        # exist in the manifest (none, since prior files are already in
        # the object; we set source=None).
        # We compute the digest for these via the prior inventory, so the
        # staging step needs to distinguish "has source on disk" from
        # "already a manifest entry". Pass a richer structure.
        current_state = prior.logical_state()
        for logical, src in files:
            validate_logical_path(logical)
            if not src.is_file():
                raise OcflError(f"not a regular file: {src}")

        # Build an effective mapping logical -> source.  Inherited entries
        # have source=None (their digests come from the prior state).
        effective: list[tuple[str, Path | None, str | None]] = []
        overlay_by_logical = {logical: src for logical, src in files}
        for logical, digest in current_state.items():
            if logical in overlay_by_logical:
                # Overlay replaces inheritance.
                continue
            effective.append((logical, None, digest))
        for logical, src in files:
            effective.append((logical, src, None))

        return self._build_version_from_triples(
            effective=effective,
            prior_inventory=prior,
            object_id=prior.id,
            message=message,
            user=user,
            digest_algorithm=prior.digest_algorithm,
            dedup=True,
        )

    # --- staged build ---------------------------------------------------

    def _build_version(
        self,
        *,
        new_logical_state_from: list[tuple[str, Path]],
        prior_inventory: Inventory | None,
        object_id: str,
        message: str | None,
        user: User | None,
        digest_algorithm: str,
        dedup: bool,
    ) -> VersionInfo:
        triples: list[tuple[str, Path | None, str | None]] = [
            (logical, src, None) for logical, src in new_logical_state_from
        ]
        return self._build_version_from_triples(
            effective=triples,
            prior_inventory=prior_inventory,
            object_id=object_id,
            message=message,
            user=user,
            digest_algorithm=digest_algorithm,
            dedup=dedup,
        )

    def _build_version_from_triples(
        self,
        *,
        effective: list[tuple[str, Path | None, str | None]],
        prior_inventory: Inventory | None,
        object_id: str,
        message: str | None,
        user: User | None,
        digest_algorithm: str,
        dedup: bool,
    ) -> VersionInfo:
        from ocfl_client.client import VersionInfo

        self._sweep_stale_staging()

        # Path-safety over the complete logical path set for this version.
        logical_paths = [logical for logical, _, _ in effective]
        check_no_prefix_conflict(logical_paths)

        next_version = _next_version_name(prior_inventory)

        # Compute digests for source-backed entries.  For inherited
        # entries, the digest comes from the prior inventory.
        resolved: list[tuple[str, str, Path | None]] = []
        for logical, src, inherited_digest in effective:
            if src is not None:
                digest = digest_file(src, digest_algorithm)
            else:
                assert inherited_digest is not None
                digest = inherited_digest
            resolved.append((logical, digest, src))

        # Build the new manifest: inherit all prior entries (§3.2.2 —
        # immutability) and add any newly-needed content paths.
        new_manifest: dict[str, list[str]] = {}
        if prior_inventory is not None:
            for d, paths in prior_inventory.manifest.items():
                new_manifest[d] = list(paths)

        content_dir = (
            prior_inventory.content_dir_name
            if prior_inventory is not None
            else DEFAULT_CONTENT_DIR
        )

        # For each logical entry, decide the content path and whether we
        # need to copy bytes into the new version.
        prepared: list[_PreparedFile] = []
        # Track content paths we've allocated inside this new version so
        # different logical paths with different bytes don't collide.
        allocated_in_new: dict[str, str] = {}  # logical -> content_path
        for logical, digest, src in resolved:
            existing = _first_manifest_path(new_manifest, digest)
            if existing is not None and dedup:
                prepared.append(
                    _PreparedFile(
                        logical_path=logical,
                        digest=digest,
                        source=src if src is not None else Path("/dev/null"),
                        content_path=existing,
                        is_new_content=False,
                    )
                )
                continue
            # New content path within the new version.
            if src is None:
                # We have no source bytes to store. This should never
                # happen: inherited digests must already be in the
                # manifest.
                raise OcflError(
                    f"no source bytes for inherited digest {digest} "
                    f"(logical {logical!r})"
                )
            content_path = f"{next_version}/{content_dir}/{logical}"
            prepared.append(
                _PreparedFile(
                    logical_path=logical,
                    digest=digest,
                    source=src,
                    content_path=content_path,
                    is_new_content=True,
                )
            )
            new_manifest.setdefault(digest, []).append(content_path)
            allocated_in_new[logical] = content_path

        # Build the state block (digest -> [logical_path, ...]).
        new_state: dict[str, list[str]] = {}
        for p in prepared:
            new_state.setdefault(p.digest, []).append(p.logical_path)

        # Build the full Version block.
        inv_user = _to_inventory_user(user)
        version_obj = Version(
            created=_now_iso(),
            state=new_state,
            message=message,
            user=inv_user,
        )

        # Copy prior versions forward.
        versions: dict[str, Version] = {}
        if prior_inventory is not None:
            versions.update(prior_inventory.versions)
        versions[next_version] = version_obj

        new_inventory = Inventory(
            id=object_id,
            type=INVENTORY_TYPE,
            digestAlgorithm=digest_algorithm,
            head=next_version,
            contentDirectory=(
                prior_inventory.content_directory if prior_inventory else None
            ),
            manifest=new_manifest,
            versions=versions,
        )

        # Stage on disk, then promote atomically.
        staging = self._fresh_staging_dir(next_version)
        try:
            self._materialize_version(staging, prepared, content_dir, digest_algorithm)
            new_inventory.write_to_dir(staging)
            write_sidecar(staging / INVENTORY_FILENAME, digest_algorithm)
            self._promote(staging, next_version, digest_algorithm)
        except Exception:
            # Best-effort cleanup; leave tmp_inventory alone for forensics.
            if staging.exists():
                shutil.rmtree(staging, ignore_errors=True)
            raise

        return VersionInfo(
            object_id=object_id,
            version=next_version,
            file_count=len(prepared),
        )

    # --- filesystem helpers --------------------------------------------

    def _fresh_staging_dir(self, version: str) -> Path:
        name = f"{STAGING_DIR_PREFIX}{version}_{secrets.token_hex(4)}"
        path = self.object_root / name
        path.mkdir()
        return path

    def _sweep_stale_staging(self) -> None:
        if not self.object_root.is_dir():
            return
        for entry in self.object_root.iterdir():
            if entry.name.startswith(STAGING_DIR_PREFIX) and entry.is_dir():
                shutil.rmtree(entry, ignore_errors=True)
        tmp_inv = self.object_root / TMP_INVENTORY_FILENAME
        if tmp_inv.exists():
            tmp_inv.unlink()

    def _materialize_version(
        self,
        staging: Path,
        prepared: list[_PreparedFile],
        content_dir_name: str,
        digest_algorithm: str,
    ) -> None:
        content_root = staging / content_dir_name
        for p in prepared:
            if not p.is_new_content:
                continue
            # p.content_path begins with "<version>/<content_dir>/<logical>".
            # Strip the leading "<version>/" so it lands inside staging.
            _, rel = p.content_path.split("/", 1)
            # rel == "<content_dir>/<logical>"
            dest = staging / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p.source, dest)
            # Defensive re-digest: bytes on disk must match the digest we
            # recorded so inventory and storage never diverge.
            actual = digest_file(dest, digest_algorithm)
            if actual.lower() != p.digest.lower():
                raise OcflError(
                    f"digest mismatch for {p.logical_path} after copy"
                )
        # Ensure the content directory exists even if every file was
        # deduplicated from a prior version (§3.3.1 W003 — SHOULD NOT
        # contain content dir when empty; we skip creating it in that
        # case).
        if any(p.is_new_content for p in prepared):
            content_root.mkdir(parents=True, exist_ok=True)

    def _promote(
        self,
        staging: Path,
        version_name: str,
        digest_algorithm: str,
    ) -> None:
        final_version = version_dir(self.object_root, version_name)
        if final_version.exists():
            raise VersionError(
                f"version directory already exists: {final_version}"
            )
        staging.rename(final_version)  # atomic on same device

        # Replace the root inventory with a byte-identical copy of the
        # newly-committed version inventory (§3.7, E064). Go via
        # tmp_inventory.json so a crash leaves either the old or the new
        # state on disk, never a partial write.
        version_inv = version_inventory_path(self.object_root, version_name)
        tmp_root = self.object_root / TMP_INVENTORY_FILENAME
        shutil.copyfile(version_inv, tmp_root)
        tmp_root.replace(root_inventory_path(self.object_root))

        _remove_other_sidecars(self.object_root, digest_algorithm)
        write_sidecar(root_inventory_path(self.object_root), digest_algorithm)


# --- module helpers ----------------------------------------------------


def _first_manifest_path(manifest: dict[str, list[str]], digest: str) -> str | None:
    paths = manifest.get(digest)
    if paths:
        return paths[0]
    lower = digest.lower()
    for k, v in manifest.items():
        if k.lower() == lower and v:
            return v[0]
    return None


def _next_version_name(prior: Inventory | None) -> str:
    if prior is None:
        return "v1"
    head = prior.head
    if not head.startswith("v"):
        raise VersionError(f"invalid prior head: {head!r}")
    n = int(head[1:])
    # Respect zero-padding of the existing naming convention.
    if head[1] == "0" and len(head) > 2:
        width = len(head) - 1
        return f"v{n + 1:0{width}d}"
    return f"v{n + 1}"


def _now_iso() -> str:
    return (
        datetime.now(tz=UTC)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _to_inventory_user(user: User | None) -> InvUser | None:
    if user is None:
        return None
    return InvUser(name=user.name, address=user.address)


def _remove_other_sidecars(object_root: Path, keep_algorithm: str) -> None:
    keep = sidecar_filename(keep_algorithm)
    for entry in object_root.iterdir():
        if (
            entry.is_file()
            and entry.name.startswith("inventory.json.")
            and entry.name != keep
        ):
            entry.unlink()
