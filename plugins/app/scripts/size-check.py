#!/usr/bin/env python3
"""size-check.py — the size ceiling of the common rules (`rules/backend.md` BE-36, `rules/frontend.md` FE-27), so no agent counts lines by reading.

  size-check.py [--base <ref>]
      the production files of the checkout that are over their ceiling, each compared
      with the commit the branch left <ref> at (default `origin/main`, else `main`).
      A failure is one line, the path first:
        a file over its ceiling that the base does not have, or has under the ceiling
        a file over its ceiling that is longer than on the base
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
default `["src/bindings.ts"]`). Read from the base, a branch cannot loosen its own gate:
a change to these settings counts once merged.

It reads the files and git, and writes nothing. Python 3.10 or later. Exit codes: 0 no
failure; 1 at least one failure, each printed; 2 usage error, a setting it does not know,
or no base to compare with.
"""

import argparse
import fnmatch
import json
import subprocess
import sys
from pathlib import Path

# What a project may set in `.claude/daneel.json` under `size-check`, with its default.
SETTINGS = {
    "rust": 600,
    "frontend": 300,
    "generated": ["src/bindings.ts"],
}
# Per kind: the rule that sets the ceiling, then the rules that say how to split.
RULES = {"rust": ("BE-36", "BE-37, BE-38"), "frontend": ("FE-27", "FE-28")}


class Stop(Exception):
    """The check cannot run; the message says why and what to do."""


def git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, check=False)


def project_root() -> Path:
    top = git(Path.cwd(), "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        raise Stop("not in a git checkout")
    return Path(top.stdout.decode().strip())


def base_commit(root: Path, ref: str | None) -> str:
    """The commit the branch left the base at."""
    for candidate in [ref] if ref else ["origin/main", "main"]:
        if git(root, "rev-parse", "--verify", "--quiet", f"{candidate}^{{commit}}").returncode == 0:
            base = git(root, "merge-base", "HEAD", candidate)
            if base.returncode == 0:
                return base.stdout.decode().strip()
            raise Stop(f"{candidate} and this branch share no commit: fetch the whole history (`fetch-depth: 0`)")
    raise Stop(f"no base to compare with: {ref or 'origin/main or main'} is no commit here; fetch it, or pass --base <ref>")


def at_base(root: Path, base: str, path: str) -> bytes | None:
    shown = git(root, "show", f"{base}:{path}")
    return shown.stdout if shown.returncode == 0 else None


def load_settings(root: Path, base: str) -> dict:
    """The defaults, overridden key by key by the base's `.claude/daneel.json`."""
    text = at_base(root, base, ".claude/daneel.json")
    try:
        own = json.loads(text).get("size-check", {}) if text else {}
    except (json.JSONDecodeError, AttributeError) as error:
        raise Stop(f".claude/daneel.json on the base is not a JSON object: {error}") from error
    if not isinstance(own, dict):
        raise Stop("size-check in .claude/daneel.json is not a JSON object")
    unknown = set(own) - set(SETTINGS)
    if unknown:
        raise Stop(f"unknown settings under size-check in .claude/daneel.json: {', '.join(sorted(unknown))}")
    settings = {**SETTINGS, **own}
    for kind in RULES:
        if type(settings[kind]) is not int or settings[kind] < 1:
            raise Stop(f"size-check.{kind} in .claude/daneel.json is not a number of lines")
    generated = settings["generated"]
    if not isinstance(generated, list) or not all(isinstance(path, str) for path in generated):
        raise Stop("size-check.generated in .claude/daneel.json is not a list of paths")
    return settings


def kind_of(path: str, generated: list[str]) -> str | None:
    """`rust`, `frontend`, or None for a file that has no ceiling."""
    if path.startswith("src-tauri/src/") and path.endswith(".rs"):
        return None if path.endswith("_tests.rs") else "rust"
    if path.startswith("src/") and path.endswith((".ts", ".tsx")):
        if path.endswith((".test.ts", ".test.tsx")) or any(fnmatch.fnmatchcase(path, name) for name in generated):
            return None
        return "frontend"
    return None


def lines(data: bytes) -> int:
    return data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)


def renamed(root: Path, base: str) -> dict[str, str]:
    """New path → old path, for each file git reads as renamed since the base."""
    listed = git(root, "diff", "-M", "--name-status", "-z", "--diff-filter=R", base, "--")
    fields = listed.stdout.decode(errors="surrogateescape").split("\0")
    return {fields[index + 2]: fields[index + 1] for index in range(0, len(fields) - 2, 3)}


def check(root: Path, base: str, settings: dict) -> tuple[list[str], int, int]:
    """The failures, the number of production files, and how many are over their ceiling."""
    listed = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "src-tauri/src", "src")
    over = []
    files = 0
    for path in sorted(set(filter(None, listed.stdout.decode(errors="surrogateescape").split("\0")))):
        kind = kind_of(path, settings["generated"])
        if kind is None or not (root / path).is_file():
            continue
        files += 1
        count = lines((root / path).read_bytes())
        if count > settings[kind]:
            over.append((path, kind, count))
    failures = []
    moves = None
    for path, kind, count in over:
        ceiling = settings[kind]
        rule, split = RULES[kind]
        before = at_base(root, base, path)
        if before is None:
            moves = renamed(root, base) if moves is None else moves
            before = at_base(root, base, moves[path]) if path in moves else None
        if before is None or lines(before) <= ceiling:
            failures.append(f"{path}: {count} lines, ceiling {ceiling} ({rule}): split it before adding to it ({split})")
        elif count > lines(before):
            failures.append(
                f"{path}: {count} lines, {lines(before)} on the base, ceiling {ceiling} ({rule}): "
                f"a file over its ceiling never grows; split it before adding to it ({split})"
            )
    return failures, files, len(over)


def main() -> int:
    parser = argparse.ArgumentParser(prog="size-check.py", description="The size ceiling of the common rules.")
    parser.add_argument("--base", metavar="<ref>", help="the base branch (default `origin/main`, else `main`)")
    args = parser.parse_args()
    try:
        root = project_root()
        base = base_commit(root, args.base)
        failures, files, over = check(root, base, load_settings(root, base))
    except Stop as stop:
        print(f"size-check: {stop}", file=sys.stderr)
        return 2
    for failure in failures:
        print(failure)
    if failures:
        print(f"size-check: {len(failures)} of {files} production files fail.")
        return 1
    print(f"size-check: no failure. {files} production files, {over} over their ceiling and no longer than on the base.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
