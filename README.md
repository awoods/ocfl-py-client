# ocfl-py-client

A small Python library and CLI for creating and evolving
[OCFL 1.1](https://ocfl.io/1.1/spec/) objects inside an OCFL Storage Root.

## Features

- **Create** an OCFL object from a directory of files
- **Update** an object (replace-semantic: new version mirrors the source directory)
- **Add** one or more files as an overlay on top of the current version
- **List** the logical contents of any version (defaults to HEAD)

The write path follows the staged-promotion pattern in the OCFL
implementation notes (§3.7): versions are assembled in a staging
directory inside the object root, then moved into place with an atomic
rename, and the root `inventory.json` is published via
`tmp_inventory.json` so a reader never sees a partial write.

## Requirements

- Python 3.11+
- [uv](https://docs.astral.sh/uv/)

## Install / run locally

```bash
git clone <this-repo>
cd ocfl-py-client
uv sync --extra dev
```

`uv sync` creates `.venv/` and installs both runtime and dev
dependencies. Two ways to run commands after that:

```bash
# Preferred — uv resolves the project venv automatically
uv run ocfl-client --help
uv run pytest -q

# Or activate the venv once per shell
source .venv/bin/activate
ocfl-client --help
pytest -q
```

If you see `ModuleNotFoundError: No module named 'pydantic'`, you're
running outside the project venv — use `uv run` or activate `.venv/`.

## CLI usage

Every command needs a storage root, either via `--root` or
`$OCFL_ROOT`:

```bash
export OCFL_ROOT=/tmp/ocfl-demo

# Create a fresh object from a directory.
ocfl-client create \
    --id urn:example:alpha \
    --src ./some-dir \
    --message "initial import" \
    --user-name Alice \
    --user-address mailto:alice@example.org

# Replace-update: new version's logical state mirrors --src.
ocfl-client update --id urn:example:alpha --src ./updated-dir

# Overlay one or more files onto the current state.
ocfl-client add \
    --id urn:example:alpha \
    --file reports/notes.txt=./local/notes.txt \
    --file images/a.png=./local/a.png

# List HEAD (or a specific version).
ocfl-client list --id urn:example:alpha
ocfl-client list --id urn:example:alpha --version v1
```

Run `ocfl-client <subcommand> --help` for the full flag list.

## Library usage

```python
from pathlib import Path
from ocfl_client import Client, User

client = Client(Path("/tmp/ocfl-demo"))
client.create(
    object_id="urn:example:alpha",
    source_dir=Path("./some-dir"),
    user=User(name="Alice"),
)
for entry in client.list("urn:example:alpha"):
    print(entry.logical_path, entry.digest, entry.content_path)
```

## Testing

```bash
uv run pytest -q            # unit + integration + CLI
uv run ruff check src tests
```

## Design decisions

- **Library / CLI split.** `cli.py` only parses argv and calls
  `Client`. Internals (digests, layouts, inventory shape, staging) can
  change without affecting CLI users.
- **Storage-root aware.** Commands take `--id` and resolve to an
  object path via a pluggable `StorageLayout`. The MVP ships the
  [0007 n-tuple-omit-prefix](https://github.com/OCFL/extensions/blob/main/docs/0007-n-tuple-omit-prefix-storage-layout.md)
  layout; the `Protocol` allows adding 0002, 0004, etc. without
  touching callers.
- **Replace semantic for `update`.** The new version's logical state
  equals the source directory — matches rsync-style expectations.
  Deletion is a side-effect of omitting a file, not a separate
  command. Use `add` for overlay semantics.
- **Forward-delta dedup by default.** Unchanged bytes are not
  re-copied into later `vN/content/` directories; the new version's
  `state` block points back at the original manifest entry (spec
  §3.5.2, impl. notes §3.6). This applies both within and across
  versions.
- **sha512 default, sha256 supported.** Per spec §3.4 / W004.
- **Pydantic inventory model.** `Inventory`/`Version`/`User` are
  pydantic v2 models enforcing path-safety rules (E051–E053, E095,
  E098–E101) and cross-field invariants (head in versions, state
  digests present in manifest).
- **Immutable prior versions.** Existing manifest entries are never
  mutated on update (spec §3.2.2); only new digests are appended.
- **No backwards-compat shims.** The API is expected to churn; the
  façade in `client.py` is the only stable surface.

## What's not in the MVP

Validation-only mode, file purging, fixity blocks, logs-directory
management, and additional storage layouts (0002 / 0004). The
extension points (`StorageLayout` protocol, `ObjectWriter` stage /
promote split) are in place to add these without restructuring.

## Project layout

```
src/ocfl_client/
├── client.py          # public façade (the only module the CLI imports)
├── cli.py             # argparse wiring
├── inventory.py       # pydantic Inventory model + canonical JSON I/O
├── digest.py          # streaming digest + sidecar I/O
├── namaste.py         # 0=ocfl_* markers
├── paths.py           # logical / content path validation
├── constants.py       # spec strings
├── errors.py          # OcflError hierarchy
├── storage/
│   ├── root.py        # StorageRoot: init / open / resolve
│   └── layout.py      # StorageLayout protocol + Ntuple007
└── object/
    ├── object_root.py # path helpers
    ├── reader.py      # load inventory, list versions
    └── writer.py      # staged version build + atomic promotion
```

## References

- [OCFL 1.1 Specification](https://ocfl.io/1.1/spec/)
- [OCFL 1.1 Implementation Notes](https://ocfl.io/1.1/implementation-notes/)
- [OCFL Extensions](https://github.com/OCFL/extensions/)
