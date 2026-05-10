from pathlib import Path

from ocfl_client.client import Client, User


def test_update_replace_creates_v2_and_dedupes(
    client: Client,
    source_v1: Path,
    source_v2_replace: Path,
    alice: User,
) -> None:
    client.create("urn:example:alpha", source_v1, user=alice, message="init")
    info = client.update(
        "urn:example:alpha", source_v2_replace, user=alice, message="replace"
    )
    assert info.version == "v2"
    # v2 logical state: greeting.txt + notes.txt (2 files; inner dropped).
    assert info.file_count == 2

    object_root = client._storage.resolve("urn:example:alpha")  # noqa: SLF001

    # Unchanged bytes are deduped: v2/content/ must not contain greeting.txt
    # because it's identical to v1's greeting.txt.
    v2_content = object_root / "v2" / "content"
    assert not (v2_content / "greeting.txt").exists()
    # The revised notes.txt is new content in v2.
    assert (v2_content / "notes.txt").read_text() == "revised notes\n"

    # v1 is immutable — its content directory still has all three files.
    v1_content = object_root / "v1" / "content"
    assert (v1_content / "greeting.txt").read_text() == "hello\n"
    assert (v1_content / "notes.txt").read_text() == "first notes\n"
    assert (v1_content / "sub" / "inner.txt").read_text() == "inner content\n"

    # List HEAD reflects the new state.
    state = {entry.logical_path for entry in client.list("urn:example:alpha")}
    assert state == {"greeting.txt", "notes.txt"}

    # Listing v1 still yields the original three files.
    v1_state = {
        entry.logical_path
        for entry in client.list("urn:example:alpha", version="v1")
    }
    assert v1_state == {"greeting.txt", "notes.txt", "sub/inner.txt"}


def test_update_reinstated_digest_points_back_to_v1(
    client: Client,
    source_v1: Path,
    tmp_path: Path,
    alice: User,
) -> None:
    client.create("urn:example:alpha", source_v1, user=alice)

    # v2 replaces content — drops 'greeting.txt'.
    src2 = tmp_path / "src2"
    src2.mkdir()
    (src2 / "notes.txt").write_text("revised\n")
    client.update("urn:example:alpha", src2, user=alice, message="drop greeting")

    # v3 re-introduces a file with the same bytes as the original greeting.
    src3 = tmp_path / "src3"
    src3.mkdir()
    (src3 / "greeting.txt").write_text("hello\n")  # same bytes as v1
    (src3 / "notes.txt").write_text("revised\n")
    client.update(
        "urn:example:alpha", src3, user=alice, message="reinstate greeting"
    )

    object_root = client._storage.resolve("urn:example:alpha")  # noqa: SLF001
    # The reinstated file must NOT create a new v3 content copy — it
    # should point back at the v1 manifest entry.
    assert not (object_root / "v3" / "content" / "greeting.txt").exists()

    entries = {
        e.logical_path: e.content_path
        for e in client.list("urn:example:alpha")
    }
    assert entries["greeting.txt"].startswith("v1/content/")
