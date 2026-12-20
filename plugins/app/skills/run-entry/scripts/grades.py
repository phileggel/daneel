#!/usr/bin/env python3
"""Does a PR body carry the source of every (b) and (c) grade, and name each test it says
was seen red?

Run-entry checks the file of the body before the PR exists (loop § 1 and § 5): a finding
deferred or rejected with no source is one a CI reviewer raises again, and a `fix` whose
body names no test is one nobody can tell was tested first.

Use:  python3 grades.py <the PR body's file> [<base>]      (base: origin/main)
Exit: 0 every (b) and (c) line carries its source, and every test said seen red is named
      1 a (b) or (c) line lacks its source, a `seen red` names no test, or a `feat` or
        `fix` says nothing of its tests (each is printed)
      2 the file, the branch, or its diff against <base>, could not be read

A grade line is any line carrying (b) or (c). A (b) line carries the `#NNN` of the issue
the finding was folded into or filed as, or `dropped` and, after a dash, why no issue
holds it. A (c) line carries, after a dash, what overrides
the finding: a path, `#NNN`, an ADR, a figure or `owner`. A (c) whose every cited path is a
file the branch changes (`git diff --name-only <base>...HEAD`) stands only when it says
`measured`, cites `owner`, a `#NNN` or an ADR, or quotes a backticked phrase the cited file
holds (loop § 5).

A list item or a paragraph that says `seen red` names, in backticks, a test of the
branch. A test file is a file the branch changes whose path holds `test` or `tests` as a
word (`tests/a.rs`, `a_test.py`, `A.test.tsx`, `ATest.kt`) or `spec` before its
extension (`a.spec.ts`, `a_spec.rb`), or whose text holds the word `test` or `tests` (a
Rust file with its tests inline). What counts is a test file's path, when its path says so, or a name a test file
holds, as the file writes it: a `file::name` counts by its name, a name cut short by `…`
by its start. The base's name is no test, nor is a name under four characters. A word
that a test file holds and that is no test's name still passes. On a branch `feat/…` or `fix/…`
(`git branch --show-current`) the body has at least one `seen red`, or `no test` and,
after a dash, why none can prove the change (loop § 1). The script proves a named test
is in the branch, not that it was red. Nothing here calls GitHub.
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
# A test seen red: the words, then a backticked name looked for in the branch's files.
SEEN_RED = re.compile(r"\bseen\s+red\b", re.IGNORECASE)
NO_TEST = re.compile(r"\bno\s+test\b\s+[—–-]\s+\S", re.IGNORECASE)
# A line that opens a list item, a heading or a table row; any other continues the one above.
OPENS = re.compile(r"\s*(?:[-*+]\s|\d+[.)]\s|#|\|)")
TESTED = ("feat", "fix")  # the kinds of branch whose body says something of its tests
SHORTEST = 4  # the characters a test's name has at least
# A path that says it holds tests: `tests/a.rs`, `a_test.py`, `A.test.tsx`, `ATest.kt`, `a.spec.ts`.
TEST_PATH = re.compile(r"(?<![A-Za-z])[Tt]ests?(?![a-z])|(?<=[a-z])Tests?(?![a-z])|[._-]spec\.")
TEST_WORD = re.compile(r"\btests?\b")

NOT_NAMED = ("`seen red` with no test named in backticks that a test file this branch changes holds"
             " (its name as the file writes it, or the test file's path)")
NO_RED = "a `feat` or `fix` whose body has no `seen red`, nor `no test` and why after a dash"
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


def items(body: str) -> list[tuple[int, str]]:
    """(first line's number, text) of each list item or paragraph of the body."""
    found: list[tuple[int, str]] = []
    continues = False
    for number, line in enumerate(body.splitlines(), 1):
        if continues and line.strip() and not OPENS.match(line):
            found[-1] = (found[-1][0], f"{found[-1][1]} {line.strip()}")
        elif line.strip():
            found.append((number, line.strip()))
        continues = bool(line.strip())
    return found


def names_a_test(text: str, held: dict[str, str], base: str) -> bool:
    """True when a backticked phrase of `text` is the path of a test file, or a name a test
    file holds. `held` gives the text of each file the branch changes that can be read."""
    tests = [body for path, body in held.items() if TEST_PATH.search(path) or TEST_WORD.search(body)]
    for quote in QUOTED.findall(text):
        path = changed_file(quote, held)
        if path and TEST_PATH.search(path):
            return True
        name = quote.rsplit("::", 1)[-1].rstrip("….")
        if len(name) >= SHORTEST and name not in (base, base.rsplit("/", 1)[-1]) and any(name in body for body in tests):
            return True
    return False


def unproven(body: str, kind: str, changed: Iterable[str] = (),
             read: Callable[[str], str | None] = lambda path: None, base: str = "origin/main") -> list[tuple[int, str, str]]:
    """(line number, what it lacks, the line) for each item that says `seen red` and names
    no test of the branch; and (0, …, "") for a body of a `feat` or `fix` branch (`kind`)
    that says nothing of its tests."""
    listed = items(body)
    red = [(number, text) for number, text in listed if SEEN_RED.search(text)]
    held = {path: text for path in changed if (text := read(path)) is not None} if red else {}
    found = [(number, NOT_NAMED, text) for number, text in red if not names_a_test(text, held, base)]
    if kind in TESTED and not red and not any(NO_TEST.search(text) for _, text in listed):
        found.append((0, NO_RED, ""))
    return found


def branch_kind() -> str:
    """What stands before the first `/` of the branch checked out: `fix` for `fix/124-sign`."""
    branch = subprocess.run(["git", "branch", "--show-current"], check=True, capture_output=True, text=True).stdout.strip()
    return branch.split("/", 1)[0]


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
        kind = branch_kind()
    except (subprocess.CalledProcessError, FileNotFoundError) as error:
        print(f"grades: the branch checked out could not be read: {error}", file=sys.stderr)
        return UNREADABLE
    try:
        changed = branch_files(base)
    except (subprocess.CalledProcessError, FileNotFoundError) as error:
        print(f"grades: the branch's diff against {base} could not be read: {error}", file=sys.stderr)
        return UNREADABLE
    found = sorted(unsourced(body, changed, read_file) + unproven(body, kind, changed, read_file, base))
    if not found:
        print(f"grades: {argv[0]} carries the source of every (b) and (c) line, and names every test it says was seen red")
        return SOURCED
    print(f"grades: {argv[0]} is refused on {len(found)} point(s):")
    for number, lacks, line in found:
        print(f"  line {number}: {lacks}: {line[:SHOWN]}" if number else f"  the body: {lacks}")
    print(f"Give each what it lacks (loop § 1 and § 5), then: python3 {Path(__file__).resolve()} {argv[0]}")
    return UNSOURCED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
