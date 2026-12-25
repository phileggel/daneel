#!/usr/bin/env python3
"""size-check.py — the size ceiling of the common rules (`rules/backend.md` BE-36, `rules/frontend.md` FE-27), so no agent counts lines by reading.

  size-check.py [--base <ref>]
      the production files of the checkout that are over their ceiling, each compared
      with the commit the branch left <ref> at (default `origin/main`, else `main`).
      A failure is one line, the path first:
        a file over its ceiling that the base does not have, or has under the ceiling:
        the line says to split it, or, for an `api.rs` or an `error.rs`, to stop and ask
        the owner (BE-39)
        a file over its ceiling that is longer than on the base: the line says how to
        make room for the change without splitting the whole file
      A file git reads as renamed is compared with its old path, so the rest of a file
      being split passes as long as it shrinks. Git reads a rename once the new path is
      staged or committed: before that, the moved file is a new one.

Production files, every line counted, the working tree's:
  Rust       `src-tauri/src/**/*.rs`, except `*_tests.rs`; ceiling 600
  frontend   `src/**/*.ts` and `*.tsx`, except `*.test.ts(x)` and generated files; ceiling 300

The ratchet is the base: no list of the files over their ceiling is kept, and each merge
makes a file's new count its limit.

What differs between projects is read from `.claude/daneel.json` as the base has it, key
`size-check`: `rust` and `frontend` (the ceilings), `generated` (paths, `*` allowed;
default `["src/bindings.ts"]`), `exempt` (production file path to the reason it has no
ceiling: a list that grows with each feature and gains no logic; default none). Read from
the base, a branch cannot loosen its own gate: a change to these settings counts once
merged. Each exempt file the base names is printed with its lines and its reason, the
line starting `exempt:`. The branch's own `exempt` is checked too, so a rename that
forgets it fails on its own branch: a path that is no production file of the checkout
is a failure.

It reads the files and git, and writes nothing. Python 3.10 or later. Exit codes: 0 no
failure; 1 at least one failure, each printed; 2 usage error, a setting it does not know
or that has no shape it reads (an exemption without its reason), or no base to compare
with.
"""

import argparse
import sys
from pathlib import Path

from check_base import SIZE_SETTINGS as SETTINGS
from check_base import Base, base_commit, guarded, kind_of, lines, load_settings, local_settings, project_root, size_settings, tracked

# Per kind: the rule that sets the ceiling, then the rules that say how to split.
RULES = {"rust": ("BE-36", "BE-37, BE-38"), "frontend": ("FE-27", "FE-28")}
# The Rust files BE-37 does not split (BE-39), by the names the rules' layout gives them.
UNSPLIT = ("api.rs", "error.rs")
# Per kind: how a change makes room in a file already over its ceiling. No rule holds it:
# such files only get fewer, and this text goes with the last of them.
ROOM = {
    "rust": (
        "In an `api.rs` or an error enum, stop and ask the owner (BE-39). In any other file, make room before the "
        "change, in commits that only move code (BE-37): first the file's inline tests, to their sibling file "
        "(TE-8); if that is not enough, one subject only"
    ),
    "frontend": "Make room before the change, in commits that only move code (FE-28): one subject only",
}
ROOM_END = (
    ", the one your lines go in, whole, to a file named after it. Gain no line by squeezing code or removing "
    "comments. If no subject moves without changing a caller outside the file, stop and ask the owner. "
    "The rest of the split is a refactor ticket's."
)
# Every failure of a file: the way out the owner alone opens.
EXEMPT = (
    " A list that grows with each feature and gains no logic (a registry, the wiring) may have no ceiling: "
    "propose it to the owner with AskUserQuestion (the file, its lines, the reason). Write the exemption "
    "(`size-check.exempt`) only on the owner's yes, in a pull request of its own, merged before the change; "
    "then rebase the branch on it."
)


def settings_of(root: Path, base: str) -> dict:
    return size_settings(load_settings(root, base, "size-check", SETTINGS))


def check(root: Path, base: str, settings: dict) -> tuple[list[str], list[str], int, int]:
    """The failures, the exempt files with their reasons, the number of production files,
    and how many are over their ceiling."""
    over = []
    exempt = []
    files = 0
    for path in tracked(root, "src-tauri/src", "src"):
        kind = kind_of(path, settings["generated"])
        if kind is None:
            continue
        files += 1
        count = lines((root / path).read_bytes())
        if path in settings["exempt"]:
            exempt.append(f"exempt: {path}, {count} lines: {settings['exempt'][path]}")
        elif count > settings[kind]:
            over.append((path, kind, count))
    failures = []
    before_of = Base(root, base)
    for path, kind, count in over:
        ceiling = settings[kind]
        rule, split = RULES[kind]
        before = before_of.read(path)
        if before is None or lines(before) <= ceiling:
            name = Path(path).name
            how = (f"an `{name}` is not split: stop and ask the owner how to cut the context (BE-39)."
                   if kind == "rust" and name in UNSPLIT else f"split it before adding to it ({split}).")
            failures.append(f"{path}: {count} lines, ceiling {ceiling} ({rule}): {how}{EXEMPT}")
        elif count > lines(before):
            failures.append(
                f"{path}: {count} lines, {lines(before)} on the base, ceiling {ceiling} ({rule}): "
                f"a file over its ceiling never grows. {ROOM[kind]}{ROOM_END}{EXEMPT}"
            )
    return failures, exempt, files, len(over)


def stale(root: Path, branch: dict) -> list[str]:
    """The branch's exemptions that name no production file of the checkout."""
    return [
        f"size-check.exempt: {path} is no production file of this checkout: name the file's new path, or remove it"
        for path in sorted(branch["exempt"])
        if not (root / path).is_file() or kind_of(path, branch["generated"]) is None
    ]


def main() -> int:
    parser = argparse.ArgumentParser(prog="size-check.py", description="The size ceiling of the common rules.")
    parser.add_argument("--base", metavar="<ref>", help="the base branch (default `origin/main`, else `main`)")
    args = parser.parse_args()
    root = project_root()
    base = base_commit(root, args.base)
    failures, exempt, files, over = check(root, base, settings_of(root, base))
    failures += stale(root, size_settings(local_settings(root, "size-check", SETTINGS)))
    for line in failures + exempt:
        print(line)
    if failures:
        print(f"size-check: {len(failures)} failure{'s' if len(failures) > 1 else ''}, {files} production files.")
        return 1
    print(f"size-check: no failure. {files} production files, {over} over their ceiling and no longer than on the base"
          f"{f', {len(exempt)} exempt' if exempt else ''}.")
    return 0


if __name__ == "__main__":
    sys.exit(guarded("size-check", main))
