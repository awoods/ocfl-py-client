"""argparse CLI for the OCFL client library.

This module is intentionally thin: it translates argv into calls on
``ocfl_client.Client`` and formats the result. Business logic lives in
the library; the CLI can change without affecting library callers.
"""

from __future__ import annotations

import argparse
import os
import sys
import traceback
from collections.abc import Callable, Sequence
from pathlib import Path

from ocfl_client.client import Client, FileEntry, User, VersionInfo
from ocfl_client.constants import DEFAULT_DIGEST_ALGORITHM, SUPPORTED_CONTENT_DIGESTS
from ocfl_client.errors import OcflError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ocfl-client",
        description="Create and evolve OCFL 1.1 objects.",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="OCFL Storage Root directory (falls back to $OCFL_ROOT).",
    )
    parser.add_argument(
        "--verbose", action="store_true", help="Print tracebacks on error."
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    _add_create_parser(subparsers)
    _add_update_parser(subparsers)
    _add_add_parser(subparsers)
    _add_list_parser(subparsers)

    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    client_factory: Callable[[Path], Client] = Client,
) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    root = args.root or _env_root()
    if root is None:
        print(
            "error: --root or $OCFL_ROOT is required",
            file=sys.stderr,
        )
        return 2

    try:
        client = client_factory(root)
        return args.handler(client, args)
    except OcflError as exc:
        print(f"error: {exc}", file=sys.stderr)
        if args.verbose:
            traceback.print_exc()
        return 1
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        if args.verbose:
            traceback.print_exc()
        return 1


# --- subcommand handlers ----------------------------------------------


def _cmd_create(client: Client, args: argparse.Namespace) -> int:
    info = client.create(
        object_id=args.id,
        source_dir=args.src,
        message=args.message,
        user=_user_from_args(args),
        digest=args.digest,
        dedup=not args.no_dedup,
    )
    _print_version_info(info)
    return 0


def _cmd_update(client: Client, args: argparse.Namespace) -> int:
    info = client.update(
        object_id=args.id,
        source_dir=args.src,
        message=args.message,
        user=_user_from_args(args),
    )
    _print_version_info(info)
    return 0


def _cmd_add(client: Client, args: argparse.Namespace) -> int:
    pairs = [_parse_file_arg(spec) for spec in args.file]
    info = client.add(
        object_id=args.id,
        files=pairs,
        message=args.message,
        user=_user_from_args(args),
    )
    _print_version_info(info)
    return 0


def _cmd_list(client: Client, args: argparse.Namespace) -> int:
    entries = client.list(args.id, version=args.version)
    _print_entries(entries)
    return 0


# --- subcommand wiring ------------------------------------------------


def _add_create_parser(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("create", help="Create a new OCFL object.")
    p.add_argument("--id", required=True)
    p.add_argument("--src", required=True, type=Path)
    p.add_argument("--message", default=None)
    p.add_argument("--user-name", dest="user_name", default=None)
    p.add_argument("--user-address", dest="user_address", default=None)
    p.add_argument(
        "--digest",
        default=DEFAULT_DIGEST_ALGORITHM,
        choices=sorted(SUPPORTED_CONTENT_DIGESTS),
    )
    p.add_argument(
        "--no-dedup",
        action="store_true",
        help="Disable forward-delta deduplication for this version.",
    )
    p.set_defaults(handler=_cmd_create)


def _add_update_parser(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser(
        "update",
        help="Create a new version whose logical state mirrors --src.",
    )
    p.add_argument("--id", required=True)
    p.add_argument("--src", required=True, type=Path)
    p.add_argument("--message", default=None)
    p.add_argument("--user-name", dest="user_name", default=None)
    p.add_argument("--user-address", dest="user_address", default=None)
    p.set_defaults(handler=_cmd_update)


def _add_add_parser(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser(
        "add",
        help="Overlay one or more files onto the current logical state.",
    )
    p.add_argument("--id", required=True)
    p.add_argument(
        "--file",
        action="append",
        required=True,
        metavar="LOGICAL=LOCAL",
        help="Logical path within the object = path to local file. Repeatable.",
    )
    p.add_argument("--message", default=None)
    p.add_argument("--user-name", dest="user_name", default=None)
    p.add_argument("--user-address", dest="user_address", default=None)
    p.set_defaults(handler=_cmd_add)


def _add_list_parser(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser(
        "list", help="List the logical state of an object at a version."
    )
    p.add_argument("--id", required=True)
    p.add_argument(
        "--version",
        default=None,
        help="Version name (e.g. v1). Defaults to HEAD.",
    )
    p.set_defaults(handler=_cmd_list)


# --- formatting / parsing helpers -------------------------------------


def _user_from_args(args: argparse.Namespace) -> User | None:
    name = getattr(args, "user_name", None)
    if not name:
        return None
    return User(name=name, address=getattr(args, "user_address", None))


def _parse_file_arg(spec: str) -> tuple[str, Path]:
    if "=" not in spec:
        raise OcflError(
            f"--file expects LOGICAL=LOCAL, got {spec!r}"
        )
    logical, local = spec.split("=", 1)
    if not logical or not local:
        raise OcflError(f"--file has empty side: {spec!r}")
    return logical, Path(local)


def _print_version_info(info: VersionInfo) -> None:
    print(f"{info.object_id}\t{info.version}\t{info.file_count} files")


def _print_entries(entries: list[FileEntry]) -> None:
    for e in entries:
        print(e.logical_path)


def _env_root() -> Path | None:
    value = os.environ.get("OCFL_ROOT")
    return Path(value) if value else None
