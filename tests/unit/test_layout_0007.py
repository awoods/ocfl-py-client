from pathlib import Path, PurePosixPath

import pytest

from ocfl_client.errors import StorageError
from ocfl_client.storage.layout import Ntuple007


def test_default_maps_colon_prefixed_id() -> None:
    layout = Ntuple007()
    # defaults: tupleSize=3, numberOfTuples=3, zeroPadding=left, reverse=False
    # id tail "12345" (5 chars) left-padded to 9 -> "000012345" ->
    # split into 3x3 -> ["000", "012", "345"], then leaf "12345".
    assert layout.object_path("urn:example:12345") == PurePosixPath(
        "000", "012", "345", "12345"
    )


def test_example1_from_extension_spec() -> None:
    # Extension §Example 1: delimiter=":", tupleSize=4, numberOfTuples=2,
    # zeroPadding=left, reverseObjectRoot=true
    layout = Ntuple007(
        delimiter=":",
        tuple_size=4,
        number_of_tuples=2,
        zero_padding="left",
        reverse_object_root=True,
    )
    assert layout.object_path("namespace:12887296") == PurePosixPath(
        "6927", "8821", "12887296"
    )
    assert layout.object_path("abc123") == PurePosixPath("321c", "ba00", "abc123")


def test_example2_multichar_delimiter_and_right_pad() -> None:
    # Extension §Example 2: delimiter="edu/", zeroPadding=right.
    layout = Ntuple007(
        delimiter="edu/",
        tuple_size=3,
        number_of_tuples=3,
        zero_padding="right",
        reverse_object_root=False,
    )
    assert layout.object_path("https://institution.edu/3448793") == PurePosixPath(
        "344", "879", "300", "3448793"
    )
    assert layout.object_path(
        "https://institution.edu/abc/edu/f8.05v"
    ) == PurePosixPath("f8.", "05v", "000", "f8.05v")


def test_id_with_no_delimiter_is_used_whole() -> None:
    layout = Ntuple007()
    assert layout.object_path("abc123").parts[-1] == "abc123"


def test_trailing_delimiter_raises() -> None:
    layout = Ntuple007()
    with pytest.raises(StorageError):
        layout.object_path("urn:example:")


def test_write_config_round_trip(tmp_path: Path) -> None:
    layout = Ntuple007(delimiter="/", tuple_size=2, number_of_tuples=4)
    layout.write_config(tmp_path)
    cfg = tmp_path / "extensions" / layout.extension_name / "config.json"
    assert cfg.is_file()
    assert "\"tupleSize\": 2" in cfg.read_text()
