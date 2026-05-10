from pathlib import Path

import pytest

from ocfl_client.constants import (
    OBJECT_NAMASTE_CONTENT,
    OBJECT_NAMASTE_FILENAME,
    ROOT_NAMASTE_FILENAME,
)
from ocfl_client.errors import StorageError
from ocfl_client.namaste import (
    detect,
    write_object_marker,
    write_root_marker,
)


def test_object_marker_contents(tmp_path: Path) -> None:
    marker = write_object_marker(tmp_path)
    assert marker.name == OBJECT_NAMASTE_FILENAME
    assert marker.read_text(encoding="utf-8") == OBJECT_NAMASTE_CONTENT


def test_detect_object(tmp_path: Path) -> None:
    write_object_marker(tmp_path)
    assert detect(tmp_path) == "object"


def test_detect_root(tmp_path: Path) -> None:
    write_root_marker(tmp_path)
    assert detect(tmp_path) == "root"


def test_detect_missing_marker(tmp_path: Path) -> None:
    assert detect(tmp_path) is None


def test_detect_conflicting_markers(tmp_path: Path) -> None:
    write_object_marker(tmp_path)
    (tmp_path / ROOT_NAMASTE_FILENAME).write_text("x", encoding="utf-8")
    with pytest.raises(StorageError):
        detect(tmp_path)
