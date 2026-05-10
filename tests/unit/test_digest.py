from pathlib import Path

import pytest

from ocfl_client.digest import (
    digest_bytes,
    digest_file,
    read_sidecar,
    verify_sidecar,
    write_sidecar,
)
from ocfl_client.errors import OcflError

# Spec §3.4 worked examples — a zero-length bitstream has known digests.
EMPTY_DIGESTS = {
    "md5": "d41d8cd98f00b204e9800998ecf8427e",
    "sha1": "da39a3ee5e6b4b0d3255bfef95601890afd80709",
    "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4"
              "649b934ca495991b7852b855",
    "sha512": "cf83e1357eefb8bdf1542850d66d8007d620e405"
              "0b5715dc83f4a921d36ce9ce47d0d13c5d85f2b0"
              "ff8318d2877eec2f63b931bd47417a81a538327a"
              "f927da3e",
}


@pytest.mark.parametrize("algorithm,expected", EMPTY_DIGESTS.items())
def test_digest_file_empty(tmp_path: Path, algorithm: str, expected: str) -> None:
    path = tmp_path / "empty"
    path.write_bytes(b"")
    assert digest_file(path, algorithm) == expected


def test_digest_bytes_matches_file(tmp_path: Path) -> None:
    data = b"hello\n"
    path = tmp_path / "f"
    path.write_bytes(data)
    assert digest_file(path, "sha512") == digest_bytes(data, "sha512")


def test_digest_unsupported_algorithm(tmp_path: Path) -> None:
    path = tmp_path / "f"
    path.write_bytes(b"")
    with pytest.raises(OcflError):
        digest_file(path, "md4")


def test_sidecar_round_trip(tmp_path: Path) -> None:
    inv = tmp_path / "inventory.json"
    inv.write_text('{"id":"x"}', encoding="utf-8")
    sidecar = write_sidecar(inv, "sha512")
    assert sidecar.name == "inventory.json.sha512"
    digest, filename = read_sidecar(sidecar)
    assert filename == "inventory.json"
    assert digest == digest_file(inv, "sha512")
    assert verify_sidecar(inv, "sha512")


def test_sidecar_detects_mismatch(tmp_path: Path) -> None:
    inv = tmp_path / "inventory.json"
    inv.write_text("original", encoding="utf-8")
    write_sidecar(inv, "sha512")
    inv.write_text("tampered", encoding="utf-8")
    assert not verify_sidecar(inv, "sha512")
