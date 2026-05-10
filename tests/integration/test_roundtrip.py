from pathlib import Path

from ocfl_client.client import Client, User
from ocfl_client.digest import verify_sidecar
from ocfl_client.inventory import Inventory


def test_create_update_add_list_roundtrip(
    client: Client, source_v1: Path, tmp_path: Path, alice: User
) -> None:
    oid = "urn:example:round"
    client.create(oid, source_v1, user=alice, message="init")

    # Replace update.
    src2 = tmp_path / "v2"
    src2.mkdir()
    (src2 / "greeting.txt").write_text("hello\n")  # deduped
    (src2 / "only-v2.txt").write_text("v2-only\n")
    client.update(oid, src2, user=alice, message="replace")

    # Overlay add.
    extra = tmp_path / "overlay.txt"
    extra.write_text("overlay\n")
    client.add(oid, [("later/overlay.txt", extra)], user=alice, message="overlay")

    object_root = client._storage.resolve(oid)  # noqa: SLF001

    # Root inventory matches v3 inventory byte-for-byte (E064).
    root_inv_bytes = (object_root / "inventory.json").read_bytes()
    v3_inv_bytes = (object_root / "v3" / "inventory.json").read_bytes()
    assert root_inv_bytes == v3_inv_bytes

    # Sidecar verifies (E061).
    assert verify_sidecar(object_root / "inventory.json", "sha512")
    assert verify_sidecar(object_root / "v3" / "inventory.json", "sha512")

    # Logical HEAD state as expected.
    head_paths = {e.logical_path for e in client.list(oid)}
    assert head_paths == {"greeting.txt", "only-v2.txt", "later/overlay.txt"}

    # Inventory roundtrips through the pydantic model unchanged.
    reparsed = Inventory.from_json(object_root / "inventory.json")
    assert reparsed.head == "v3"
    assert reparsed.version_names() == ["v1", "v2", "v3"]

    # v1 content remains intact (§3.2.2 immutability).
    assert (object_root / "v1" / "content" / "greeting.txt").read_text() == "hello\n"
