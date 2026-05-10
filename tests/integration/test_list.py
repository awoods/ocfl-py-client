import pytest

from ocfl_client.client import Client, User
from ocfl_client.errors import InventoryError, ObjectNotFoundError


def test_list_defaults_to_head(client: Client, source_v1, alice: User) -> None:
    client.create("urn:example:gamma", source_v1, user=alice)
    entries = client.list("urn:example:gamma")
    assert sorted(e.logical_path for e in entries) == [
        "greeting.txt",
        "notes.txt",
        "sub/inner.txt",
    ]


def test_list_unknown_object(client: Client) -> None:
    with pytest.raises(ObjectNotFoundError):
        client.list("urn:example:nope")


def test_list_unknown_version(client: Client, source_v1, alice: User) -> None:
    client.create("urn:example:gamma", source_v1, user=alice)
    with pytest.raises(InventoryError):
        client.list("urn:example:gamma", version="v99")
