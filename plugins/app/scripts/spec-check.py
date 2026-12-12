#!/usr/bin/env python3
"""spec-check.py — what a script can decide about a spec, so no agent decides it by reading.

  spec-check.py lint <spec> [--readme <file>] [--sections <a,b>] [--id <regex>] [--base <commit>] [--all]
      the findings of `app:spec-reviewer` that need no judgement, one per line, under the
      reviewer's own groups:
        A  a required section missing; no rule; a rule's ID not in the pattern; the
           trigram not in the spec README; the trigram missing from the title
        D  the trigram used by another spec of the folder
        H  a scenario with no title, or whose last cell holds text and no rule, or a
           rule of no spec of the folder; a line holding more than one sentence, or
           more than 20 words; more than 4 scenarios added or changed
      then, for the reviewer to judge, the added or changed rules no scenario names.
      Of a spec that changed, only the findings the change brings: one the spec had
      before is not the change's. `--all` prints those too. A spec that is new, or the
      same as before, has every finding printed.
  spec-check.py tests <spec> [<ID>...]
      for each rule and scenario of the spec (or the IDs given), the places of the project
      in the working directory that name its ID outside the spec's folder, or that none
      does. The spec may sit in a repository of its own, cloned in the project. A place is no proof of a test: the
      agent reads it. No place is proof that no test names the ID.

A rule is a paragraph that begins with a bold title holding its ID (`**ORD-010 — Title**`),
up to the next rule or heading, or a table row whose first cell is its ID; a rule's ID
may end in a letter (`ORD-010A`). A scenario is a table row whose first cell is a
trigram, `-S` and a number (`ORD-S1`), whatever its section: its title in bold, a blank
line and its steps, then what the owner sees, then, in its last cell, the IDs of the
rules it shows, of any spec of the folder, or nothing when it says everything itself. The trigram is what precedes the hyphen in the
rules' IDs. A cell's lines are what `<br>` parts: a step a line, after its number
(`1. `). A line's sentences and words are counted outside what it quotes (`code`, "a
message", « un message »), which may hold several.

What a project's spec README defines is given by the agent, which reads it; the defaults:
  --readme    `README.md` beside the spec; its folder holds the specs a scenario names
  --sections  `Context,Business Rules`, the sections every spec has
  --id        `[A-Z]{3}-\\d{3}`, the pattern of a rule's ID
  --base      what the change is measured against: `HEAD` when the spec differs from it
              (a draft not committed yet), else where the branch left `main`

`tests` matches an ID whatever its case, with `-`, `_` or nothing at each hyphen
(`ORD-S1`, `ord_s1`), in every file git tracks or would track, but Markdown and the
spec's folder. A place that names a former example (`ORD-010-E1`) does not name its rule.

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
RULE = re.compile(rf"\*\*({SHAPE})(?![A-Za-z0-9])")
ROW = re.compile(rf"\|\s*\**({SHAPE})\**\s*\|")  # a rule's row
SCENARIO = re.compile(r"\|\s*\**([A-Z][A-Z0-9]*-S\d+)\**\s*\|")  # a scenario's row
NAMED = re.compile(rf"(?<![A-Za-z0-9-]){SHAPE}(?![A-Za-z0-9])")  # a rule's ID, in a scenario's last cell
TITLE = re.compile(r"\*\*[^*]+\*\*\s*<br\s*/?>", re.IGNORECASE)  # a scenario's bold title, then its break
FENCES = ("```", "~~~")
QUOTED = re.compile(r"`[^`]*`|\"[^\"]*\"|“[^”]*”|«[^»]*»")
SHORTENED = re.compile(r"\b(e\.g|i\.e|etc|vs|cf)\.", re.IGNORECASE)
SENTENCE_END = re.compile(r"[.!?…][)\]]*\s+(?=\S)")
BREAK = re.compile(r"<br\s*/?>", re.IGNORECASE)
NUMBER = re.compile(r"\s*\d+[.)]\s+")
SCENARIOS_AT_MOST = 4
WORDS_AT_MOST = 20
PLACES_SHOWN = 5


class Unreadable(Exception):
    """Exit code 2; the message says what."""


def parse(text: str) -> dict:
    """The spec's title, its headings, its rules (ID → text) and its scenarios (ID → cells
    after the ID)."""
    spec = {"title": "", "headings": [], "rules": {}, "scenarios": {}}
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
        scenario = SCENARIO.match(line.strip())
        if scenario:
            spec["scenarios"][scenario[1]] = [cell.strip() for cell in re.split(r"(?<!\\)\|", row_inside(line))][1:]
            continue
        row = ROW.match(line.strip())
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


def row_inside(line: str) -> str:
    """A table row without its outer pipes, an empty last cell kept (`| a | b ||`)."""
    line = line.strip()
    return line[line.startswith("|"):len(line) - (line.endswith("|") and not line.endswith("\\|"))]


def named(cells: list[str]) -> list[str]:
    """The rules a scenario names: the IDs of its last cell."""
    return NAMED.findall(cells[-1]) if len(cells) > 1 else []


def folder_specs(readme: Path, spec_file: Path) -> list[dict]:
    """Every spec of the folder that holds the README (else the spec's own), the spec too."""
    top = readme.parent if readme.is_file() else spec_file.parent
    return [parse(other.read_text(encoding="utf-8", errors="replace")) for other in sorted(top.rglob("*.md"))
            if other.resolve() != readme.resolve()]


def flat(text: str) -> str:
    return " ".join(text.split())


GROUPS = ("A — Structure", "D — DDD and architecture", "H — Scenarios")


def lines_of(cell: str) -> list[str]:
    """A cell's lines, what they quote left out, a step's number and a title aside."""
    plain = SHORTENED.sub(lambda short: short.group(1), QUOTED.sub("Q", TITLE.sub("", cell, count=1)))
    return [NUMBER.sub("", line, count=1).strip() for line in BREAK.split(plain)]


def sentences(cell: str) -> int:
    """How many sentences the fullest line of a cell holds."""
    return max(len(SENTENCE_END.findall(line)) + 1 if line else 0 for line in lines_of(cell))


def words(cell: str) -> int:
    """How many words the longest line of a cell holds."""
    return max(len(line.split()) for line in lines_of(cell))


def findings(spec: dict, spec_file: Path, readme: Path, sections: list[str], pattern: re.Pattern,
             known: set[str]) -> dict[str, list[str]]:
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
            a.append(f"🔴 {rule} — its ID is not in the pattern `{pattern.pattern}`")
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
    for scenario, cells in spec["scenarios"].items():
        if not cells or not TITLE.match(cells[0]):
            h.append(f"🟡 {scenario} — no title: its first cell starts with it in bold, then a blank line (`**A title**<br><br>`)")
        rules = named(cells)
        if not rules and not (len(cells) == 3 and not cells[-1]):
            h.append(f"🔴 {scenario} — its last cell holds no rule: the IDs of the rules it shows, or nothing when it says everything itself")
        for rule in rules:
            if rule not in known:
                h.append(f"🔴 {scenario} — names {rule}, a rule of no spec of the folder")
        text = cells[:-1] if len(cells) > 1 else cells
        most = max((sentences(cell) for cell in text), default=0)
        if most > 1:
            h.append(f"🟡 {scenario} — a line of {most} sentences: one sentence a line, a step each (`<br>` between two)")
        longest = max((words(cell) for cell in text), default=0)
        if longest > WORDS_AT_MOST:
            h.append(f"🟡 {scenario} — a line of {longest} words: {WORDS_AT_MOST} at most, short sentences")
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
    others = folder_specs(readme, spec_file)
    known = {rule for other in [spec, *others] for rule in other["rules"]}
    found = findings(spec, spec_file, readme, sections, pattern, known)
    if was_text.strip() and was_text != now_text and not args.all:
        had = findings(was, spec_file, readme, sections, pattern, known)
        found = {group: [finding for finding in lines if finding not in had[group]] for group, lines in found.items()}
    changed = [scenario for scenario, cells in spec["scenarios"].items() if was["scenarios"].get(scenario) != cells]
    if len(changed) > SCENARIOS_AT_MOST:
        found[GROUPS[2]].append(f"🟡 {len(changed)} scenarios added or changed: past {SCENARIOS_AT_MOST} the owner says whether the task splits by behaviour, and no scenario is dropped to fit")

    lines = []
    for title, group in found.items():
        if group:
            lines += [title, *(f"- {finding}" for finding in group)]
    lines = lines or ["No finding."]
    shown = {rule for other in [spec, *others] for cells in other["scenarios"].values() for rule in named(cells)}
    bare = [rule for rule, text in spec["rules"].items() if flat(text) != flat(was["rules"].get(rule, "")) and rule not in shown]
    if bare:
        lines += ["", "To judge: added or changed rules no scenario names: " + ", ".join(bare) + "."]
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
    idents = args.ids or [*spec["rules"], *spec["scenarios"]]
    if not idents:
        return ["No rule and no scenario in this spec."]
    listed = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    if listed.returncode != 0:
        raise Unreadable(f"git ls-files failed: {listed.stderr.decode().strip()}")
    folder = spec_file.parent.resolve()
    names = {ident: re.compile(r"(?<![A-Za-z0-9])" + r"[-_]?".join(map(re.escape, ident.split("-")))
                               + r"(?![A-Za-z0-9])(?![-_]?E\d)", re.IGNORECASE)  # a former example's ID is not the rule's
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
    two = kinds.add_parser("tests", help="the places that name each rule and scenario")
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
