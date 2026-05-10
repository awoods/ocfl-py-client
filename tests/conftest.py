from pathlib import Path

import pytest

from ocfl_client.client import Client, User


@pytest.fixture
def storage_root(tmp_path: Path) -> Path:
    return tmp_path / "root"


@pytest.fixture
def client(storage_root: Path) -> Client:
    return Client(storage_root)


@pytest.fixture
def alice() -> User:
    return User(name="Alice", address="mailto:alice@example.org")


@pytest.fixture
def source_v1(tmp_path: Path) -> Path:
    src = tmp_path / "src1"
    src.mkdir()
    (src / "greeting.txt").write_text("hello\n")
    (src / "notes.txt").write_text("first notes\n")
    nested = src / "sub"
    nested.mkdir()
    (nested / "inner.txt").write_text("inner content\n")
    return src


@pytest.fixture
def source_v2_replace(tmp_path: Path) -> Path:
    """Replace-update source: greeting unchanged, notes changed, inner dropped."""
    src = tmp_path / "src2"
    src.mkdir()
    (src / "greeting.txt").write_text("hello\n")  # same bytes -> dedup
    (src / "notes.txt").write_text("revised notes\n")
    return src
