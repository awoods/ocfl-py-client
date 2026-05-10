from pathlib import Path

import pytest

from ocfl_client.errors import InventoryError, PathError
from ocfl_client.inventory import Inventory


def _minimal(**overrides: object) -> dict:
    data = {
        "id": "http://example.org/x",
        "type": "https://ocfl.io/1.1/spec/#inventory",
        "digestAlgorithm": "sha512",
        "head": "v1",
        "manifest": {
            "abc": ["v1/content/file.txt"],
        },
        "versions": {
            "v1": {
                "created": "2024-01-01T00:00:00Z",
                "state": {"abc": ["file.txt"]},
            }
        },
    }
    data.update(overrides)  # type: ignore[arg-type]
    return data


def test_minimal_inventory_parses() -> None:
    inv = Inventory.model_validate(_minimal())
    assert inv.head == "v1"
    assert inv.content_dir_name == "content"
    assert inv.logical_state() == {"file.txt": "abc"}


def test_head_must_reference_known_version() -> None:
    with pytest.raises(InventoryError):
        Inventory.model_validate(_minimal(head="v2"))


def test_state_digest_must_be_in_manifest() -> None:
    data = _minimal()
    data["versions"]["v1"]["state"] = {"ZZZ": ["file.txt"]}
    with pytest.raises(InventoryError):
        Inventory.model_validate(data)


def test_reject_bad_content_path() -> None:
    data = _minimal()
    data["manifest"] = {"abc": ["/v1/content/file.txt"]}
    with pytest.raises(PathError):
        Inventory.model_validate(data)


def test_reject_prefix_conflict_in_state() -> None:
    data = _minimal()
    data["manifest"]["def"] = ["v1/content/foo"]
    data["versions"]["v1"]["state"] = {
        "abc": ["foo"],
        "def": ["foo/bar.txt"],
    }
    # Add corresponding manifest entry to avoid the unrelated-state error.
    data["manifest"]["def"] = ["v1/content/foo/bar.txt"]
    with pytest.raises(PathError):
        Inventory.model_validate(data)


def test_reject_bad_content_directory() -> None:
    with pytest.raises(InventoryError):
        Inventory.model_validate(_minimal(contentDirectory="a/b"))
    with pytest.raises(InventoryError):
        Inventory.model_validate(_minimal(contentDirectory=".."))


def test_reject_missing_timezone() -> None:
    data = _minimal()
    data["versions"]["v1"]["created"] = "2024-01-01T00:00:00"
    with pytest.raises(InventoryError):
        Inventory.model_validate(data)


def test_reject_unsupported_digest_algorithm() -> None:
    with pytest.raises(InventoryError):
        Inventory.model_validate(_minimal(digestAlgorithm="md5"))


def test_version_names_ordered_numerically() -> None:
    data = _minimal()
    data["manifest"]["def"] = ["v2/content/file.txt"]
    data["versions"]["v2"] = {
        "created": "2024-02-01T00:00:00Z",
        "state": {"def": ["file.txt"]},
    }
    data["head"] = "v10"
    data["manifest"]["ghi"] = ["v10/content/file.txt"]
    data["versions"]["v10"] = {
        "created": "2024-10-01T00:00:00Z",
        "state": {"ghi": ["file.txt"]},
    }
    inv = Inventory.model_validate(data)
    assert inv.version_names() == ["v1", "v2", "v10"]


def test_resolve_content_is_case_insensitive() -> None:
    data = _minimal()
    data["manifest"] = {"ABC": ["v1/content/file.txt"]}
    data["versions"]["v1"]["state"] = {"abc": ["file.txt"]}
    inv = Inventory.model_validate(data)
    assert inv.resolve_content("abc") == "v1/content/file.txt"


def test_round_trip_via_json(tmp_path: Path) -> None:
    inv = Inventory.model_validate(_minimal())
    inv.write_to_dir(tmp_path)
    loaded = Inventory.from_json(tmp_path / "inventory.json")
    assert loaded.model_dump() == inv.model_dump()


def test_extra_keys_rejected() -> None:
    from pydantic import ValidationError

    data = _minimal()
    data["unknown"] = "x"
    with pytest.raises(ValidationError):
        Inventory.model_validate(data)
