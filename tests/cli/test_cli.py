from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from ocfl_client.cli import build_parser, main


def test_parser_accepts_create_args() -> None:
    parser = build_parser()
    args = parser.parse_args(
        [
            "--root",
            "/tmp/r",
            "create",
            "--id",
            "urn:x",
            "--src",
            "/tmp/src",
            "--message",
            "m",
            "--user-name",
            "Alice",
        ]
    )
    assert args.command == "create"
    assert args.id == "urn:x"
    assert args.src == Path("/tmp/src")
    assert args.user_name == "Alice"


def test_parser_rejects_unknown_command() -> None:
    parser = build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["--root", "/tmp/r", "zork"])


def test_main_requires_root(capsys, monkeypatch) -> None:
    monkeypatch.delenv("OCFL_ROOT", raising=False)
    rc = main(["list", "--id", "x"])
    assert rc == 2
    err = capsys.readouterr().err
    assert "OCFL_ROOT" in err


def test_main_create_and_list_via_env(tmp_path: Path, monkeypatch, capsys) -> None:
    # Source content.
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.txt").write_text("A")
    (src / "b.txt").write_text("B")

    monkeypatch.setenv("OCFL_ROOT", str(tmp_path / "root"))

    rc = main(
        [
            "create",
            "--id",
            "urn:cli:1",
            "--src",
            str(src),
            "--message",
            "init",
            "--user-name",
            "Alice",
        ]
    )
    assert rc == 0
    capsys.readouterr()  # drain

    rc = main(["list", "--id", "urn:cli:1"])
    assert rc == 0
    out = capsys.readouterr().out.strip().splitlines()
    assert sorted(out) == ["a.txt", "b.txt"]


def test_main_update_then_list_specific_version(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    src1 = tmp_path / "s1"
    src1.mkdir()
    (src1 / "only-v1.txt").write_text("v1")

    src2 = tmp_path / "s2"
    src2.mkdir()
    (src2 / "only-v2.txt").write_text("v2")

    monkeypatch.setenv("OCFL_ROOT", str(tmp_path / "root"))

    assert main(
        ["create", "--id", "urn:cli:u", "--src", str(src1), "--user-name", "A"]
    ) == 0
    capsys.readouterr()
    assert main(
        ["update", "--id", "urn:cli:u", "--src", str(src2), "--user-name", "A"]
    ) == 0
    capsys.readouterr()

    # HEAD == v2.
    assert main(["list", "--id", "urn:cli:u"]) == 0
    assert capsys.readouterr().out.strip() == "only-v2.txt"

    # v1 still accessible.
    assert main(["list", "--id", "urn:cli:u", "--version", "v1"]) == 0
    assert capsys.readouterr().out.strip() == "only-v1.txt"


def test_main_add_overlay(tmp_path: Path, monkeypatch, capsys) -> None:
    src = tmp_path / "s"
    src.mkdir()
    (src / "keep.txt").write_text("K")
    monkeypatch.setenv("OCFL_ROOT", str(tmp_path / "root"))
    assert main(
        ["create", "--id", "urn:cli:a", "--src", str(src), "--user-name", "A"]
    ) == 0
    capsys.readouterr()

    extra = tmp_path / "extra.txt"
    extra.write_text("E")
    rc = main(
        [
            "add",
            "--id",
            "urn:cli:a",
            "--file",
            f"sub/extra.txt={extra}",
            "--user-name",
            "A",
        ]
    )
    assert rc == 0
    capsys.readouterr()

    assert main(["list", "--id", "urn:cli:a"]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert sorted(lines) == ["keep.txt", "sub/extra.txt"]


def test_main_missing_object_nonzero(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setenv("OCFL_ROOT", str(tmp_path / "root"))
    rc = main(["list", "--id", "urn:cli:ghost"])
    assert rc == 1
    assert "urn:cli:ghost" in capsys.readouterr().err


def test_entry_point_smoke(tmp_path: Path) -> None:
    """End-to-end: spawn the console script as a subprocess."""
    src = tmp_path / "src"
    src.mkdir()
    (src / "f.txt").write_text("x")
    env = {"OCFL_ROOT": str(tmp_path / "root"), "PATH": _get_path()}

    # Create via module invocation (no reliance on console-script PATH).
    create = subprocess.run(
        [
            sys.executable,
            "-m",
            "ocfl_client",
            "create",
            "--id",
            "urn:sub:1",
            "--src",
            str(src),
            "--user-name",
            "A",
        ],
        env=env,
        capture_output=True,
        text=True,
    )
    assert create.returncode == 0, create.stderr

    listing = subprocess.run(
        [
            sys.executable,
            "-m",
            "ocfl_client",
            "list",
            "--id",
            "urn:sub:1",
        ],
        env=env,
        capture_output=True,
        text=True,
    )
    assert listing.returncode == 0
    assert listing.stdout.strip() == "f.txt"


def _get_path() -> str:
    import os

    return os.environ.get("PATH", "")
