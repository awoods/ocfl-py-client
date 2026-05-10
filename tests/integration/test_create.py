import json
from pathlib import Path

from ocfl_client.client import Client, User
from ocfl_client.constants import (
    INVENTORY_FILENAME,
    INVENTORY_TYPE,
    OBJECT_NAMASTE_FILENAME,
)


def test_create_lays_down_valid_object(
    client: Client, storage_root: Path, source_v1: Path, alice: User
) -> None:
    info = client.create(
        "urn:example:alpha",
        source_v1,
        message="init",
        user=alice,
    )
    assert info.version == "v1"
    assert info.file_count == 3

    object_root = client._storage.resolve("urn:example:alpha")  # noqa: SLF001
    assert object_root.is_dir()
    assert (object_root / OBJECT_NAMASTE_FILENAME).is_file()
    root_inv = object_root / INVENTORY_FILENAME
    assert root_inv.is_file()
    assert (object_root / "inventory.json.sha512").is_file()

    v1_inv = object_root / "v1" / INVENTORY_FILENAME
    assert v1_inv.is_file()
    # E064: root inventory == version inventory for HEAD.
    assert root_inv.read_bytes() == v1_inv.read_bytes()

    inv = json.loads(root_inv.read_text())
    assert inv["id"] == "urn:example:alpha"
    assert inv["type"] == INVENTORY_TYPE
    assert inv["head"] == "v1"
    assert inv["digestAlgorithm"] == "sha512"
    assert inv["versions"]["v1"]["message"] == "init"
    assert inv["versions"]["v1"]["user"] == {
        "name": "Alice",
        "address": "mailto:alice@example.org",
    }

    # Content was copied.
    content_dir = object_root / "v1" / "content"
    assert (content_dir / "greeting.txt").read_text() == "hello\n"
    assert (content_dir / "sub" / "inner.txt").read_text() == "inner content\n"


def test_create_refuses_existing_object(
    client: Client, source_v1: Path, alice: User
) -> None:
    client.create("urn:example:alpha", source_v1, user=alice)
    import pytest

    from ocfl_client.errors import ObjectExistsError

    with pytest.raises(ObjectExistsError):
        client.create("urn:example:alpha", source_v1, user=alice)
