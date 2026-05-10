"""File digest computation and inventory sidecar I/O (spec §3.4, §3.6)."""

from __future__ import annotations

import hashlib
from pathlib import Path

from ocfl_client.constants import FIXITY_DIGESTS, SUPPORTED_CONTENT_DIGESTS
from ocfl_client.errors import InventoryError, OcflError

_CHUNK = 1024 * 1024  # 1 MiB


def _hashlib_name(algorithm: str) -> str:
    if algorithm == "blake2b-512":
        return "blake2b"
    return algorithm


def digest_file(path: Path, algorithm: str) -> str:
    """Return the lower-case hex digest of *path* using *algorithm*.

    Streams the file to bound memory use regardless of size.
    """
    if algorithm not in FIXITY_DIGESTS:
        raise OcflError(f"unsupported digest algorithm: {algorithm!r}")
    hasher = hashlib.new(_hashlib_name(algorithm))
    with path.open("rb") as fh:
        while chunk := fh.read(_CHUNK):
            hasher.update(chunk)
    return hasher.hexdigest()


def digest_bytes(data: bytes, algorithm: str) -> str:
    if algorithm not in FIXITY_DIGESTS:
        raise OcflError(f"unsupported digest algorithm: {algorithm!r}")
    hasher = hashlib.new(_hashlib_name(algorithm))
    hasher.update(data)
    return hasher.hexdigest()


def sidecar_filename(algorithm: str) -> str:
    """Return the inventory sidecar filename (§3.6)."""
    if algorithm not in SUPPORTED_CONTENT_DIGESTS:
        raise OcflError(
            f"digest algorithm {algorithm!r} is not valid for content-addressing"
        )
    return f"inventory.json.{algorithm}"


def write_sidecar(inventory_path: Path, algorithm: str) -> Path:
    """Compute the digest of *inventory_path* and write its sidecar (§3.6)."""
    digest = digest_file(inventory_path, algorithm)
    sidecar = inventory_path.parent / sidecar_filename(algorithm)
    sidecar.write_text(f"{digest} {inventory_path.name}\n", encoding="utf-8")
    return sidecar


def read_sidecar(sidecar_path: Path) -> tuple[str, str]:
    """Parse a sidecar file, returning ``(digest, filename)`` (§3.6)."""
    text = sidecar_path.read_text(encoding="utf-8").strip()
    # One or more whitespace characters separate digest from filename.
    parts = text.split(None, 1)
    if len(parts) != 2:
        raise InventoryError(
            f"malformed inventory sidecar at {sidecar_path}", code="E061"
        )
    return parts[0], parts[1]


def verify_sidecar(inventory_path: Path, algorithm: str) -> bool:
    """Return True when the sidecar digest matches the inventory."""
    sidecar = inventory_path.parent / sidecar_filename(algorithm)
    expected, name = read_sidecar(sidecar)
    if name != inventory_path.name:
        return False
    return expected.lower() == digest_file(inventory_path, algorithm).lower()
