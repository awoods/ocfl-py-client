from pathlib import Path

from ocfl_client.client import Client, User


def test_add_overlay_creates_new_version(
    client: Client, source_v1: Path, tmp_path: Path, alice: User
) -> None:
    client.create("urn:example:beta", source_v1, user=alice)

    new_file = tmp_path / "extra.txt"
    new_file.write_text("brand new\n")

    info = client.add(
        "urn:example:beta",
        [("reports/extra.txt", new_file)],
        user=alice,
        message="add extra",
    )
    assert info.version == "v2"

    state = {
        e.logical_path for e in client.list("urn:example:beta")
    }
    # Prior logical paths preserved, plus the overlay.
    assert "greeting.txt" in state
    assert "notes.txt" in state
    assert "sub/inner.txt" in state
    assert "reports/extra.txt" in state


def test_add_collision_replaces_existing_path(
    client: Client, source_v1: Path, tmp_path: Path, alice: User
) -> None:
    client.create("urn:example:beta", source_v1, user=alice)

    updated = tmp_path / "g.txt"
    updated.write_text("goodbye\n")

    client.add(
        "urn:example:beta",
        [("greeting.txt", updated)],
        user=alice,
        message="update greeting",
    )

    entries = {
        e.logical_path: e for e in client.list("urn:example:beta")
    }
    assert entries["greeting.txt"].content_path.startswith("v2/content/")
