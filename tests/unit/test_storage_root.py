from pathlib import Path

import pytest

from ocfl_client.constants import ROOT_NAMASTE_FILENAME
from ocfl_client.errors import StorageError
from ocfl_client.storage.layout import Ntuple007
from ocfl_client.storage.root import OCFL_LAYOUT_FILENAME, StorageRoot


def test_init_creates_root_files(tmp_path: Path) -> None:
    root = StorageRoot.open_or_init(tmp_path / "r")
    assert (root.path / ROOT_NAMASTE_FILENAME).is_file()
    assert (root.path / OCFL_LAYOUT_FILENAME).is_file()
    assert (
        root.path
        / "extensions"
        / "0007-n-tuple-omit-prefix-storage-layout"
        / "config.json"
    ).is_file()


def test_reopen_existing_root_preserves_layout(tmp_path: Path) -> None:
    custom = Ntuple007(tuple_size=2, number_of_tuples=2)
    r1 = StorageRoot.open_or_init(tmp_path / "r", layout=custom)
    r2 = StorageRoot.open(r1.path)
    # Reading the config back must yield the same parameters.
    assert isinstance(r2.layout, Ntuple007)
    assert r2.layout.tuple_size == 2
    assert r2.layout.number_of_tuples == 2


def test_resolve_is_deterministic(tmp_path: Path) -> None:
    root = StorageRoot.open_or_init(tmp_path / "r")
    path = root.resolve("namespace:abc")
    assert path.is_relative_to(root.path)
    assert path.name == "abc"


def test_open_errors_on_non_root(tmp_path: Path) -> None:
    (tmp_path / "file").write_text("x")
    with pytest.raises(StorageError):
        StorageRoot.open(tmp_path)


def test_init_refuses_non_empty_non_root_dir(tmp_path: Path) -> None:
    (tmp_path / "other").write_text("x")
    with pytest.raises(StorageError):
        StorageRoot.open_or_init(tmp_path)
