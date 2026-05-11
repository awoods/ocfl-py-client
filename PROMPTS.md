# How this project was built with AI

This project was written in a single session with Claude Code (Anthropic's
Opus 4.7). The exchange consisted of four user prompts, a handful of
clarifying questions from Claude, and iterative tool-driven execution. This
file reproduces the *functional* prompts — the ones that shaped the work —
along with a short note on how each was used.

---

## 1. Kickoff — read the spec and produce an implementation plan

> Deeply read and understand the OCFL specification: 1.1.0 at
> `1.1.0/spec/index.md`. Also, the implementation notes are very helpful
> to understand practical nuance when implementing the spec, see
> `1.1.0/implementation-notes/index.md`.
>
> Please create an implementation plan for an OCFL client library written
> in Python, using uv, with unit tests, that also exposes an argparse CLI
> for performing the following functions:
> - create an OCFL object from a directory of files
> - update an OCFL object from a directory of files
> - add one or more files to an OCFL object
> - list the contents of an OCFL object at a given version of the object,
>   default to the 'head' version
>
> We will be iterating on, adding and removing functionality from the API
> of this new Python project. Therefore, make sure is designed to be
> refactored as needed.

**How it was used.** Claude entered plan mode: read the 1,375-line spec
and 683-line implementation notes end-to-end, surveyed sibling
directories (`extensions/`, the existing `ocfl-py`), asked four
clarifying questions (see below), and wrote an implementation plan to a
dedicated plan file. Nothing was written to the project directory yet.

### Clarifying questions Claude asked (and the answers given)

| Question | Answer |
| --- | --- |
| Where should the project live? | Sibling path: `../ocfl-py-client` |
| Scope: single object vs storage root? | Storage-root aware |
| `update` semantic? | Replace (directory == new logical state) |
| Defaults for digest / dedup? | sha512 + dedup on |
| Python version and deps? | Python 3.11+, pydantic allowed |
| Root resolution? | `--root` flag *or* `$OCFL_ROOT` env |
| Which storage layout? | Extension 0007 (n-tuple omit-prefix) |

These locked down decisions that a terse "implement OCFL in Python"
prompt would have left ambiguous. The plan was then approved as-is.

## 2. Implement

> Implement the plan, and let me know if you get to a point that would
> be interesting for me to see/test.

**How it was used.** Claude worked top-down through the plan, tracking
progress with a task list, and paused briefly once after all 64 library
+ integration tests passed but before the CLI was wired — that was the
natural "interesting to see" checkpoint. Work order:

1. `uv init` the project, wire `pyproject.toml` (pydantic dep, pytest /
   ruff / mypy dev deps, `ocfl-client` console script).
2. Core primitives: `constants.py`, `errors.py`, `digest.py`,
   `namaste.py`, `paths.py` + unit tests.
3. `inventory.py` — pydantic v2 models with path-safety and cross-field
   validators mirroring the spec's validation codes.
4. `storage/layout.py` + `storage/root.py` — 0007 layout behind a
   `StorageLayout` Protocol, with a storage-root init/open/resolve
   surface.
5. `object/reader.py` and `object/writer.py` — the writer implements
   the staged-promotion pattern from implementation-notes §3.7.
6. `client.py` façade + integration tests (create / replace-update /
   overlay-add / list / full roundtrip).
7. `cli.py` with argparse, in-process and subprocess CLI tests.
8. End-to-end manual smoke test against `/tmp/ocfl-demo`.

Tests and ruff were run after each step. Two real bugs surfaced (a
`set()` that silently dropped duplicates; a wrong test expectation) —
Claude diagnosed and fixed each before moving on.

## 3. Write a README for the repo

> create a standard Github README.md for this project. Be sure to
> consider an audience that is interested in running this application
> locally. Include some of the design decisions; and be concise.

**How it was used.** Claude wrote `README.md` in one pass: project
overview, uv install/run instructions (including the
`ModuleNotFoundError` footgun that had actually come up in this
session), CLI and library examples, test commands, concise design
decisions section, MVP-scope caveats, and a project-layout map. No
edits were needed.

## 4. This file

> For an audience that is curious about how AI was used to build this
> project, create a markdown file that includes the functional prompts
> with brief comments describing how you used the prompts.

**How it was used.** Generated this document.

---

## What the collaboration looked like in practice

- **Planning first, code second.** The entire design was written to a
  plan file and approved before any project code was touched. This kept
  revisions cheap.
- **Clarifying questions replaced guesswork.** Seven multiple-choice
  questions turned a generic prompt into a concrete, buildable spec.
- **Tests were written alongside each module**, not bolted on at the
  end — so regressions showed up within seconds of being introduced.
- **Claude ran its own verification**: `uv sync`, `pytest`, `ruff`, and
  a real CLI smoke test against a temporary storage root. The user was
  only pulled in at the one natural checkpoint.
- **Minimal churn after the plan.** No feature was added that the plan
  didn't call out; everything excluded (validation-only mode, fixity
  blocks, additional layouts) stayed excluded and is noted as future
  work in the README.

Total human input over the session: four prompts + answers to seven
clarifying questions.
