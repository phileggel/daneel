#!/usr/bin/env python3
"""spec-check.py — what a script can decide about a spec, so no agent decides it by reading.

  spec-check.py lint <spec> [--readme <file>] [--sections <a,b>] [--id <regex>] [--base <commit>] [--all]
      the findings of `app:spec-reviewer` that need no judgement, one per line, under the
      reviewer's own groups:
        A  a required section missing; no rule; a rule's ID not in the pattern; the
           trigram not in the spec README; the trigram missing from the title
        D  the trigram used by another spec of the folder
        H  an example whose ID names no rule; a line of a cell holding more than one
           sentence; more than 12 examples added or changed
      then, for the reviewer to judge, the added or changed rules that have no example.
      Of a spec that changed, only the findings the change brings: one the spec had
      before is not the change's. `--all` prints those too. A spec that is new, or the
      same as before, has every finding printed.
  spec-check.py tests <spec> [<ID>...]
      for each rule and example of the spec (or the IDs given), the places of the project
      in the working directory that name its ID outside the spec's folder, or that none
      does. The spec may sit in a repository of its own, cloned in the project. A place is no proof of a test: the
      agent reads it. No place is proof that no test names the ID.

A rule is a paragraph that begins with a bold title holding its ID (`**ORD-010 — Title**`),
up to the next rule or heading, or a table row whose first cell is its ID. An example is
a table row whose first cell is a rule's ID, then `-E` and a number (`ORD-010-E1`),
whatever its section; a rule's ID may end in a letter (`ORD-010A`, its example
`ORD-010A-E1`). The trigram is what precedes the hyphen in the rules' IDs. A cell's lines
are what `<br>` parts: a use case's steps, one a line, each after its number (`1. `).
A line's sentences are counted outside what it quotes (`code`, "a message", « un
message »), which may hold several.

What a project's spec README defines is given by the agent, which reads it; the defaults:
  --readme    `README.md` beside the spec
  --sections  `Context,Business Rules`, the sections every spec has
  --id        `[A-Z]{3}-\\d{3}`, the pattern of a rule's ID
  --base      what the change is measured against: `HEAD` when the spec differs from it
              (a draft not committed yet), else where the branch left `main`

`tests` matches an ID whatever its case, with `-`, `_` or nothing at each hyphen
(`ORD-010-E1`, `ord_010_e1`), in every file git tracks or would track, but Markdown and
the spec's folder. A place that names an example does not name its rule.

It reads files and git, and writes nothing. Exit codes: 0 it ran, the findings or "No
finding." printed; 2 usage error, or a spec or a commit that cannot be read.
"""

import argparse
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

HEADING = re.compile(r"(#{1,6})\s+(.*)")
SHAPE = r"[A-Z][A-Z0-9]*-\d+[A-Za-z]?"  # what a rule's ID looks like, whatever the project's pattern
EXAMPLE = r"-E\d+"  # what an example's ID adds to its rule's
RULE = re.compile(rf"\*\*({SHAPE})(?![A-Za-z0-9])")
ROW = re.compile(rf"\|\s*\**({SHAPE})({EXAMPLE})?\**\s*\|")  # a rule's row, or an example's
FENCES = ("```", "~~~")
QUOTED = re.compile(r"`[^`]*`|\"[^\"]*\"|“[^”]*”|«[^»]*»")
SHORTENED = re.compile(r"\b(e\.g|i\.e|etc|vs|cf)\.", re.IGNORECASE)
SENTENCE_END = re.compile(r"[.!?…][)\]]*\s+(?=\S)")
BREAK = re.compile(r"<br\s*/?>", re.IGNORECASE)
NUMBER = re.compile(r"\s*\d+[.)]\s+")
EXAMPLES_AT_MOST = 12
PLACES_SHOWN = 5


class Unreadable(Exception):
    """Exit code 2; the message says what."""


def parse(text: str) -> dict:
    """The spec's title, its headings, its rules (ID → text) and its examples (ID → cells)."""
    spec = {"title": "", "headings": [], "rules": {}, "examples": {}}
    fenced, rule = False, None
    for line in text.splitlines():
        fence = line.lstrip().startswith(FENCES)
        plain = not fenced and not fence
        fenced = fenced != fence
        heading = HEADING.match(line) if plain else None
        if heading:
            name = heading[2].strip()
            spec["headings"].append(name)
            if len(heading[1]) == 1 and not spec["title"]:
                spec["title"] = name
            rule = None
            continue
        if not plain:
            if rule:
                spec["rules"][rule] += line + "\n"
            continue
        row = ROW.match(line.strip())
        if row and row[2]:
            spec["examples"][row[1] + row[2]] = [cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
            continue
        if row:
            spec["rules"][row[1]] = line.strip() + "\n"
            continue
        start = RULE.match(line)
        if start:
            rule = start[1]
            spec["rules"].setdefault(rule, "")
        if rule:
            spec["rules"][rule] += line + "\n"
    return spec


def git(folder: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(folder), *args], capture_output=True)


def before(spec: Path, base: str | None) -> str:
    """The spec as it was before the change, or nothing when it is new or git has none."""
    folder = spec.parent
    top = git(folder, "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        if base:
            raise Unreadable(f"{spec} is not under git: --base cannot be read")
        return ""
    root = Path(top.stdout.decode().rstrip("\n"))
    path = spec.resolve().relative_to(root.resolve()).as_posix()

    def at(commit: str) -> str | None:
        blob = git(root, "cat-file", "blob", f"{commit}:{path}")
        return blob.stdout.decode("utf-8", errors="replace") if blob.returncode == 0 else None

    if base:
        if base.startswith("-") or git(root, "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}").returncode != 0:
            raise Unreadable(f"--base {base} is not a commit here")
        return at(base) or ""
    now = spec.read_text(encoding="utf-8", errors="replace")
    head = at("HEAD")
    if head is not None and head != now:
        return head
    fork = git(root, "merge-base", "HEAD", "main")
    return (at(fork.stdout.decode().strip()) or "") if fork.returncode == 0 else (head or "")


def rule_of(example: str) -> str:
    """The ID of the rule an example is of."""
    return example.rsplit("-E", 1)[0]


def flat(text: str) -> str:
    return " ".join(text.split())


GROUPS = ("A — Structure", "D — DDD and architecture", "H — Examples")


def sentences(cell: str) -> int:
    """How many sentences the fullest line of a cell holds, what it quotes left out and a
    step's number aside."""
    plain = SHORTENED.sub(lambda short: short.group(1), QUOTED.sub("Q", cell))
    return max(len(SENTENCE_END.findall(NUMBER.sub("", line, count=1).strip())) + 1 for line in BREAK.split(plain))


def findings(spec: dict, spec_file: Path, readme: Path, sections: list[str], pattern: re.Pattern) -> dict[str, list[str]]:
    """What one version of the spec holds, by group."""
    a, d, h = [], [], []
    headings = {heading.casefold() for heading in spec["headings"]}
    for section in sections:
        if section.casefold() not in headings:
            a.append(f"🔴 the section `{section}` is missing")
    if not spec["rules"]:
        a.append("🔴 no rule: no ID in a bold title that begins a paragraph (`**ORD-010 — Title**`) nor in a table row's first cell")
    for rule in spec["rules"]:
        if not pattern.fullmatch(rule):
            lettered = rule[-1].islower() and rule[:-1] in spec["rules"]  # an example as it was written before
            a.append(f"🔴 {rule} — its ID is not in the pattern `{pattern.pattern}`"
                     + (f"; an example of {rule[:-1]} is `{rule[:-1]}-E` and a number" if lettered else ""))
    trigrams = Counter(rule.split("-")[0] for rule in spec["rules"])
    trigram = trigrams.most_common(1)[0][0] if trigrams else None
    if trigram:
        word = re.compile(rf"(?<![A-Za-z0-9]){re.escape(trigram)}(?![A-Za-z0-9])")
        if not readme.is_file():
            a.append(f"🔴 {trigram} — no spec README at {readme}: the trigram is registered nowhere")
        elif not word.search(readme.read_text(encoding="utf-8", errors="replace")):
            a.append(f"🔴 {trigram} — the trigram is not registered in {readme.name}")
        if not word.search(spec["title"]):
            a.append(f"🟡 {trigram} — the trigram is missing from the title")
        for other in sorted(spec_file.parent.glob("*.md")):
            if other.resolve() in (spec_file.resolve(), readme.resolve()):
                continue
            theirs = parse(other.read_text(encoding="utf-8", errors="replace"))["rules"]
            if any(rule.split("-")[0] == trigram for rule in theirs):
                d.append(f"🟡 {trigram} — the trigram of {other.name} too")
    for example, cells in spec["examples"].items():
        rule = rule_of(example)
        if rule not in spec["rules"]:
            h.append(f"🔴 {example} — no rule {rule} in this spec")
        longest = max((sentences(cell) for cell in cells), default=0)
        if longest > 1:
            h.append(f"🟡 {example} — a line of {longest} sentences: one sentence a line, a step each (`<br>` between two)")
    return dict(zip(GROUPS, (a, d, h)))


def lint(args: argparse.Namespace) -> list[str]:
    spec_file = Path(args.spec)
    if not spec_file.is_file():
        raise Unreadable(f"{args.spec} is not a file")
    try:
        pattern = re.compile(args.id)
    except re.error as error:
        raise Unreadable(f"--id is not a regular expression: {error}") from error
    sections = [name.strip() for name in args.sections.split(",") if name.strip()]
    readme = Path(args.readme) if args.readme else spec_file.with_name("README.md")
    now_text, was_text = spec_file.read_text(encoding="utf-8", errors="replace"), before(spec_file, args.base)
    spec, was = parse(now_text), parse(was_text)
    found = findings(spec, spec_file, readme, sections, pattern)
    if was_text.strip() and was_text != now_text and not args.all:
        had = findings(was, spec_file, readme, sections, pattern)
        found = {group: [finding for finding in lines if finding not in had[group]] for group, lines in found.items()}
    changed = [example for example, cells in spec["examples"].items() if was["examples"].get(example) != cells]
    if len(changed) > EXAMPLES_AT_MOST:
        found[GROUPS[2]].append(f"🟡 {len(changed)} examples added or changed: {EXAMPLES_AT_MOST} at most in one change, the task splits")

    lines = []
    for title, group in found.items():
        if group:
            lines += [title, *(f"- {finding}" for finding in group)]
    lines = lines or ["No finding."]
    proved = {rule_of(example) for example in spec["examples"]}
    bare = [rule for rule, text in spec["rules"].items() if flat(text) != flat(was["rules"].get(rule, "")) and rule not in proved]
    if bare:
        lines += ["", "To judge: added or changed rules with no example: " + ", ".join(bare) + "."]
    return lines


def tests(args: argparse.Namespace) -> list[str]:
    spec_file = Path(args.spec)
    if not spec_file.is_file():
        raise Unreadable(f"{args.spec} is not a file")
    top = git(Path.cwd(), "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        raise Unreadable("the working directory is not a git checkout")
    root = Path(top.stdout.decode().rstrip("\n")).resolve()
    spec = parse(spec_file.read_text(encoding="utf-8", errors="replace"))
    idents = args.ids or [*spec["rules"], *spec["examples"]]
    if not idents:
        return ["No rule and no example in this spec."]
    listed = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    if listed.returncode != 0:
        raise Unreadable(f"git ls-files failed: {listed.stderr.decode().strip()}")
    folder = spec_file.parent.resolve()
    names = {ident: re.compile(r"(?<![A-Za-z0-9])" + r"[-_]?".join(map(re.escape, ident.split("-")))
                               + r"(?![A-Za-z0-9])(?![-_]?E\d)", re.IGNORECASE)  # its example's ID is not the rule's
             for ident in idents}
    places: dict[str, list[str]] = {ident: [] for ident in idents}
    for path in sorted(set(filter(None, listed.stdout.decode("utf-8", errors="replace").split("\0")))):
        file = root / path
        if path.endswith(".md") or folder in file.resolve().parents or not file.is_file():
            continue
        try:
            text = file.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for number, line in enumerate(text.splitlines(), 1):
            for ident, name in names.items():
                if name.search(line):
                    places[ident].append(f"{path}:{number}")
    width = max(map(len, idents))
    lines = []
    for ident in idents:
        found = places[ident]
        more = f", and {len(found) - PLACES_SHOWN} more" if len(found) > PLACES_SHOWN else ""
        lines.append(f"{ident:<{width}}  " + (", ".join(found[:PLACES_SHOWN]) + more if found else "❌ no file names it"))
    named = sum(bool(found) for found in places.values())
    lines += ["", f"Named: {named}/{len(idents)}. A place is to read: only a test that exercises the behaviour counts."]
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="spec-check.py", description="What a script can decide about a spec.")
    kinds = parser.add_subparsers(dest="kind", required=True)
    one = kinds.add_parser("lint", help="the reviewer's findings that need no judgement")
    one.add_argument("spec")
    one.add_argument("--readme", metavar="<file>")
    one.add_argument("--sections", default="Context,Business Rules", metavar="<a,b>")
    one.add_argument("--id", default=r"[A-Z]{3}-\d{3}", metavar="<regex>")
    one.add_argument("--base", metavar="<commit>")
    one.add_argument("--all", action="store_true", help="also the findings the spec had before the change")
    two = kinds.add_parser("tests", help="the places that name each rule and example")
    two.add_argument("spec")
    two.add_argument("ids", nargs="*", metavar="<ID>")
    args = parser.parse_args(argv)
    try:
        lines = lint(args) if args.kind == "lint" else tests(args)
    except Unreadable as unreadable:
        print(f"spec-check: {unreadable}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
