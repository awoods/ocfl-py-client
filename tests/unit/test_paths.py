from pathlib import Path

import pytest

from ocfl_client.errors import PathError
from ocfl_client.paths import (
    check_no_prefix_conflict,
    validate_content_path,
    validate_logical_path,
    walk_source,
)


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "/a",
        "a/",
        "a//b",
        "./a",
        "a/./b",
        "a/../b",
        "..",
        ".",
    ],
)
def test_validate_logical_rejects(bad: str) -> None:
    with pytest.raises(PathError):
        validate_logical_path(bad)


@pytest.mark.parametrize(
    "good",
    ["a", "a/b", "foo/bar.xml", "deep/nested/file.txt", "a b/c d.txt"],
)
def test_validate_logical_accepts(good: str) -> None:
    validate_logical_path(good)
    validate_content_path(good)


def test_prefix_conflict_detects_parent() -> None:
    with pytest.raises(PathError):
        check_no_prefix_conflict(["foo", "foo/bar.xml"])


def test_prefix_conflict_accepts_siblings() -> None:
    check_no_prefix_conflict(["foo/a", "foo/b", "baz/c"])


def test_prefix_conflict_duplicate() -> None:
    with pytest.raises(PathError):
        check_no_prefix_conflict(["foo", "foo"])


def test_walk_source_yields_files(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("A")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "b.txt").write_text("B")
    # Empty directories are ignored.
    (tmp_path / "empty").mkdir()

    found = dict(walk_source(tmp_path))
    assert set(found.keys()) == {"a.txt", "sub/b.txt"}
    assert found["a.txt"].read_text() == "A"
