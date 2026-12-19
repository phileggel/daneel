#!/usr/bin/env python3
"""Does every (b) and (c) grade of a PR body carry its source?

Run-entry checks the file of the body before the PR exists (loop § 5): a finding
deferred or rejected with no source is one a CI reviewer raises again.

Use:  python3 grades.py <the PR body's file> [<base>]      (base: origin/main)
Exit: 0 every (b) and (c) line carries its source
      1 a (b) or (c) line lacks its source (each is printed)
      2 the file, or the branch's diff against <base>, could not be read

A grade line is any line carrying (b) or (c). A (b) line carries the `#NNN` of the issue
the finding was folded into or filed as, or `dropped` and, after a dash, why no issue
holds it. A (c) line carries, after a dash, what overrides
the finding: a path, `#NNN`, an ADR, a figure or `owner`. A (c) whose every cited path is a
file the branch changes (`git diff --name-only <base>...HEAD`) stands only when it says
`measured`, cites `owner`, a `#NNN` or an ADR, or quotes a backticked phrase the cited file
holds (loop § 5). Nothing here calls GitHub.
"""

from __future__ import annotations

import re
import subprocess
import sys
from collections.abc import Callable, Iterable
from pathlib import Path

SOURCED, UNSOURCED, UNREADABLE = 0, 1, 2

ISSUE = re.compile(r"#\d+")
# A finding that is true and gets no issue: the word, a dash, then the reason.
DROPPED = re.compile(r"\bdropped\s+[—–-]\s+\S", re.IGNORECASE)
DASH = re.compile(r"\s[—–-]\s")
# A figure (an issue's number and most rule IDs carry one), an ADR, the owner, a path.
CITATION = re.compile(r"\d|\bADR\b|\bowner\b|[\w.-]+/[\w./-]+|\b[\w-]{2,}\.[A-Za-z]{1,5}\b", re.IGNORECASE)
PATH = re.compile(r"[\w.-]+/[\w./-]*[\w-]|\b[\w-]{2,}\.[A-Za-z]{1,5}\b")
# What lets a (c) on the branch's own files stand: a measurement, the owner, an issue, an ADR.
STANDS = re.compile(r"\bmeasured\b|\bowner\b|#\d+|\bADR\b", re.IGNORECASE)
QUOTED = re.compile(r"`([^`]+)`")

NO_ISSUE = "(b) with no #NNN, nor `dropped` and why after a dash"
NO_CITATION = "(c) with no citation after a dash (a path, #NNN, an ADR, a figure or `owner`)"
BRANCH_ONLY = ("(c) citing only files this branch changes (cite main or a file it leaves alone,"
               " say `measured`, cite `owner`, #NNN or an ADR, or quote the cited file's code)")
SHOWN = 100  # the characters of a refused line that are printed


def changed_file(cited: str, changed: Iterable[str]) -> str | None:
    """The branch's changed file a cited path (`src/a.rs:12`, or a bare `a.rs`) names."""
    cited = cited.split(":", 1)[0]
    return next((path for path in changed if path == cited or path.endswith("/" + cited)), None)


def stands_on_the_branch(source: str, changed: Iterable[str], read: Callable[[str], str | None]) -> bool:
    """False when every path `source` cites is a file the branch changes, and it neither
    says `measured`, cites `owner`, a `#NNN` or an ADR, nor quotes what a cited file holds."""
    cited = [changed_file(path, changed) for path in PATH.findall(source)]
    if not cited or None in cited or STANDS.search(source):
        return True
    quotes = [quote for quote in QUOTED.findall(source) if not PATH.fullmatch(quote.split(":", 1)[0])]
    texts = [text for text in map(read, cited) if text]
    return any(quote in text for quote in quotes for text in texts)


def unsourced(body: str, changed: Iterable[str] = (),
              read: Callable[[str], str | None] = lambda path: None) -> list[tuple[int, str, str]]:
    """(line number, what it lacks, the line) for each (b) or (c) line without its source.
    `changed` lists the files the branch changes; `read` gives one's text."""
    changed = tuple(changed)
    found = []
    for number, line in enumerate(body.splitlines(), 1):
        if "(b)" in line and not ISSUE.search(line) and not DROPPED.search(line):
            found.append((number, NO_ISSUE, line.strip()))
        if "(c)" in line:
            after = DASH.split(line.split("(c)", 1)[1], maxsplit=1)
            if len(after) < 2 or not CITATION.search(after[1]):
                found.append((number, NO_CITATION, line.strip()))
            elif not stands_on_the_branch(after[1], changed, read):
                found.append((number, BRANCH_ONLY, line.strip()))
    return found


def branch_files(base: str) -> list[str]:
    """The files the branch changes since it left `base`."""
    return subprocess.run(["git", "diff", "--name-only", f"{base}...HEAD"],
                          check=True, capture_output=True, text=True).stdout.split()


def read_file(path: str) -> str | None:
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def main(argv: list[str]) -> int:
    if len(argv) not in (1, 2):
        print("usage: grades.py <the PR body's file> [<base>]", file=sys.stderr)
        return UNREADABLE
    try:
        body = Path(argv[0]).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        print(f"grades: {argv[0]} could not be read: {error}", file=sys.stderr)
        return UNREADABLE
    base = argv[1] if len(argv) == 2 else "origin/main"
    try:
        changed = branch_files(base)
    except (subprocess.CalledProcessError, FileNotFoundError) as error:
        print(f"grades: the branch's diff against {base} could not be read: {error}", file=sys.stderr)
        return UNREADABLE
    found = unsourced(body, changed, read_file)
    if not found:
        print(f"grades: every (b) and (c) line of {argv[0]} carries its source")
        return SOURCED
    print(f"grades: {len(found)} grade line(s) of {argv[0]} lack their source:")
    for number, lacks, line in found:
        print(f"  line {number}: {lacks}: {line[:SHOWN]}")
    print(f"Give each its source (loop § 5), then: python3 {Path(__file__).resolve()} {argv[0]}")
    return UNSOURCED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
