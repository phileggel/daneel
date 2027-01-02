#!/usr/bin/env python3
"""spec-check.py — what a script can decide about a spec, so no agent decides it by reading.

  spec-check.py lint <spec> [--readme <file>] [--sections <a,b>] [--id <regex>] [--scopes <a,b>] [--base <commit>] [--all]
      the findings of `app:spec-reviewer` that need no judgement, one per line, under the
      reviewer's own groups:
        A  a required section missing; no rule; a rule's ID not in the pattern; the
           trigram not in the spec README; the trigram missing from the title; a rule
           whose bold title is not `ID — Title`, or that says nothing after it
        B  a rule whose title ends with no scope, or with one that is not allowed; for a
           table's row, one with no such scope in a cell or at a cell's end, in brackets
        D  the trigram used by another spec of the folder
        H  a scenario with no title, or whose last cell holds text and no rule, or a
           rule of no spec of the folder; a line holding more than one sentence, or
           more than 20 words; a text in quotation marks; what the owner sees naming
           a step, or a line of it with no object in bold, or with several
      then, for the reviewer to judge, the added or changed rules no scenario names;
      then, to read, the rules the change leaves alone, in any spec of the folder, that
      cite a rule it adds, changes or removes: one of them may still say what the
      changed rule said before. The folder is the README's: give `--readme` for a spec
      in a subfolder, or only that subfolder is searched.
      Of a spec that changed, only the findings the change brings: one the spec had
      before is not the change's. `--all` prints those too. A spec that is new, or the
      same as before, has every finding printed.
  spec-check.py scenarios <spec>... [--base <commit>]
      how many scenarios the change adds or changes, over every spec given: a line of
      information, no finding. Past what one task holds, a second line says to propose
      a split to the owner, and that none is merged or dropped to fit.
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
message", « un message »), which may hold several. A text of the screen is in code, not
in quotation marks. What the owner sees is the scenario's cell before its rules, where
the row has the four columns: each line holds one object in bold, except a line with no
word outside its texts of the screen (`Too late to cancel.`, or `Months`: 0, `2 skipped`).

The title's format is read of a rule that is a paragraph, not of a table's row; neither it
nor the scope is read of a rule said removed (`**ORD-030** — removed`).

What a project's spec README defines is given by the agent, which reads it; the defaults:
  --readme    `README.md` beside the spec; its folder holds the specs a scenario names
  --sections  `Context,Business Rules`, the sections every spec has
  --id        `[A-Z]{3}-\\d{3}`, the pattern of a rule's ID
  --scopes    `frontend,backend,frontend + backend`, in whatever order around the `+`;
              empty where a rule has none
  --base      what the change is measured against: `HEAD` when the spec differs from it
              (a draft not committed yet), else where the branch left `main`

`tests` matches an ID whatever its case, with `-`, `_` or nothing at each hyphen
(`ORD-S1`, `ord_s1`), in every file git tracks or would track, but Markdown and the
spec's folder. A place that names a former example (`ORD-010-E1`) does not name its rule.

It reads files and git, and writes nothing. Exit codes: 0 it ran, the findings, "No
finding." or the count printed; 2 usage error, or a spec or a commit that cannot be read.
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
QUOTES = re.compile(r"\"[^\"]+\"|“[^”]+”|«[^»]+»")  # a text in quotation marks, code left out before
BOLD = re.compile(r"\*\*[^*]+\*\*")
STEP_NAMED = re.compile(r"\b(?:steps?|étapes?)\s+\d", re.IGNORECASE)
ONLY_CODE = re.compile(r"(?:`[^`]+`|[^\w`]|\d)+")  # a line of texts of the screen only: no word outside code
SCENARIOS_AT_MOST = 4  # past it the owner is asked whether the task splits; no text an agent reads holds it
WORDS_AT_MOST = 20
PLACES_SHOWN = 5


TITLED = re.compile(rf"\*\*{SHAPE}(?: \([^()]*\))? — ([^*]*[^*\s])\s*\*\*(.*)")
GONE = r"(?:removed|retired|deleted)(?:\*\*|\s*[:.,;(—–]|\s+-|\s*$|\s+(?:in|by|since|on)\s+(?:#|PR\b|[A-Z]{3}-|\d))"  # said of the rule: `Deleted orders stay` is a title
REMOVED = re.compile(rf"\*\*{SHAPE}(?:\*\*)?\W+{GONE}", re.IGNORECASE)
LAST_BRACKETS = re.compile(r"\(([^()]*)\)\W*$")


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


def placed(spec: Path) -> tuple[Path, str] | None:
    """The spec's repository and its path there, or None outside git."""
    top = git(spec.parent, "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        return None
    root = Path(top.stdout.decode().rstrip("\n"))
    return root, spec.resolve().relative_to(root.resolve()).as_posix()


def at(root: Path, commit: str, path: str) -> str | None:
    blob = git(root, "cat-file", "blob", f"{commit}:{path}")
    return blob.stdout.decode("utf-8", errors="replace") if blob.returncode == 0 else None


def measured_from(spec: Path, base: str | None) -> str | None:
    """The commit the change to the spec is measured against: `base` when given, `HEAD`
    when the spec differs from it, else where the branch left `main`. None outside git."""
    where = placed(spec)
    if base or not where:
        return base
    head = at(where[0], "HEAD", where[1])
    if head is not None and head != spec.read_text(encoding="utf-8", errors="replace"):
        return "HEAD"
    fork = git(where[0], "merge-base", "HEAD", "main")
    return fork.stdout.decode().strip() if fork.returncode == 0 else "HEAD"


def before(spec: Path, base: str | None) -> str:
    """The spec as it was before the change, or nothing when it is new or git has none."""
    where = placed(spec)
    if not where:
        if base:
            raise Unreadable(f"{spec} is not under git: --base cannot be read")
        return ""
    if base and (base.startswith("-") or git(where[0], "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}").returncode != 0):
        raise Unreadable(f"--base {base} is not a commit here")
    return at(where[0], measured_from(spec, base), where[1]) or ""


def row_inside(line: str) -> str:
    """A table row without its outer pipes, an empty last cell kept (`| a | b ||`)."""
    line = line.strip()
    return line[line.startswith("|"):len(line) - (line.endswith("|") and not line.endswith("\\|"))]


def named(cells: list[str]) -> list[str]:
    """The rules a scenario names: the IDs of its last cell."""
    return NAMED.findall(cells[-1]) if len(cells) > 1 else []


def folder_files(readme: Path, spec_file: Path) -> list[Path]:
    """Every spec of the folder that holds the README (else the spec's own), the spec too."""
    top = readme.parent if readme.is_file() else spec_file.parent
    return [other for other in sorted(top.rglob("*.md")) if other.resolve() != readme.resolve()]


def folder_specs(readme: Path, spec_file: Path) -> list[dict]:
    return [parse(other.read_text(encoding="utf-8", errors="replace")) for other in folder_files(readme, spec_file)]


def citing(spec_file: Path, readme: Path, base: str | None, changed: list[str]) -> list[str]:
    """The rules the change leaves alone, in any spec of the folder, that cite a rule it
    changed: `ORD-040 (ORD-010)`, with its file when it is another spec's. Every spec is
    measured against the commit the linted one is: a rule another spec got earlier in the
    task, committed since, is one this change leaves alone."""
    cites = {rule: re.compile(rf"(?<![A-Za-z0-9-]){re.escape(rule)}(?![A-Za-z0-9])(?!-[A-Z]\d)") for rule in changed}
    top = readme.parent if readme.is_file() else spec_file.parent
    commit = measured_from(spec_file, base)
    found = []
    for other in folder_files(readme, spec_file):
        text = other.read_text(encoding="utf-8", errors="replace")
        if not any(cite.search(text) for cite in cites.values()):
            continue
        was = parse(before(other, commit))["rules"]
        where = "" if other.resolve() == spec_file.resolve() else f" of {other.resolve().relative_to(top.resolve()).as_posix()}"
        for rule, body in parse(text)["rules"].items():
            if rule in cites or flat(body) != flat(was.get(rule, "")):
                continue  # a rule the change wrote, here or in another drafted spec, is read already
            cited = [name for name, cite in cites.items() if cite.search(body)]
            if cited:
                found.append(f"{rule}{where} ({', '.join(cited)})")
    return found


def flat(text: str) -> str:
    return " ".join(text.split())


GROUPS = ("A — Structure", "B — Rule quality", "D — DDD and architecture", "H — Scenarios")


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


def scope_of(text: str) -> frozenset[str]:
    """A scope, whatever the order of its sides: `backend + frontend`."""
    return frozenset(side.strip().casefold() for side in text.split("+"))


def findings(spec: dict, spec_file: Path, readme: Path, sections: list[str], pattern: re.Pattern,
             known: set[str], scopes: list[str]) -> dict[str, list[str]]:
    """What one version of the spec holds, by group."""
    a, b, d, h = [], [], [], []
    headings = {heading.casefold() for heading in spec["headings"]}
    for section in sections:
        if section.casefold() not in headings:
            a.append(f"🔴 the section `{section}` is missing")
    if not spec["rules"]:
        a.append("🔴 no rule: no ID in a bold title that begins a paragraph (`**ORD-010 — Title**`) nor in a table row's first cell")
    for rule in spec["rules"]:
        if not pattern.fullmatch(rule):
            a.append(f"🔴 {rule} — its ID is not in the pattern `{pattern.pattern}`")
    allowed = {scope_of(scope) for scope in scopes}
    for rule, text in spec["rules"].items():
        if text.startswith("|"):
            held = [cell.strip(" *`") for cell in row_inside(text.strip()).split("|")]
            held += [ends[1] for cell in held if (ends := LAST_BRACKETS.search(cell))]
            if allowed and not any(scope_of(cell) in allowed for cell in held) and not any(re.match(GONE, cell, re.I) for cell in held):
                b.append(f"🔴 {rule} — no cell of its row holds a scope the README allows: {', '.join(f'`{scope}`' for scope in scopes)}")
            continue
        if REMOVED.match(flat(text)):
            continue
        titled = TITLED.match(flat(text))
        if not titled:
            a.append(f"🟡 {rule} — its bold title is not `{rule} — Title`")
            continue
        if not titled[2].strip(" :"):
            a.append(f"🟡 {rule} — nothing after its title says what must be true")
        ends = LAST_BRACKETS.search(titled[1])
        if allowed and (not ends or scope_of(ends[1]) not in allowed):
            b.append(f"🔴 {rule} — its title ends with no scope the README allows: {', '.join(f'`({scope})`' for scope in scopes)}")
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
        if any(QUOTES.search(re.sub(r"`[^`]*`", "", cell)) for cell in text):
            h.append(f"🟡 {scenario} — a text in quotation marks: a text of the screen is in code (`Too late to cancel.`), with no quotation marks")
        if len(cells) == 3:  # ID, scenario, what the owner sees, rules
            seen = [line.strip() for line in BREAK.split(cells[1]) if line.strip()]
            if any(STEP_NAMED.search(re.sub(r"`[^`]*`", "", line)) for line in seen):
                h.append(f"🟡 {scenario} — what the owner sees names a step: it holds what is seen once the last step is done; "
                         "what is seen on the way is a line `Note: …` under its step, and two results to judge are two scenarios")
            objects = [len(BOLD.findall(line)) for line in seen if not ONLY_CODE.fullmatch(line)]
            if any(count == 0 for count in objects):
                h.append(f"🟡 {scenario} — a line of what the owner sees with no object in bold: the object to look at, "
                         "a glossary word (`The **payment** is still 412.30.`); a line that is only a text of the screen has none")
            if any(count > 1 for count in objects):
                h.append(f"🟡 {scenario} — a line of what the owner sees with several objects in bold: one object per line")
    return dict(zip(GROUPS, (a, b, d, h)))


def lint(args: argparse.Namespace) -> list[str]:
    spec_file = Path(args.spec)
    if not spec_file.is_file():
        raise Unreadable(f"{args.spec} is not a file")
    try:
        pattern = re.compile(args.id)
    except re.error as error:
        raise Unreadable(f"--id is not a regular expression: {error}") from error
    sections = [name.strip() for name in args.sections.split(",") if name.strip()]
    scopes = [name.strip() for name in args.scopes.split(",") if name.strip()]
    readme = Path(args.readme) if args.readme else spec_file.with_name("README.md")
    now_text, was_text = spec_file.read_text(encoding="utf-8", errors="replace"), before(spec_file, args.base)
    spec, was = parse(now_text), parse(was_text)
    others = folder_specs(readme, spec_file)
    known = {rule for other in [spec, *others] for rule in other["rules"]}
    found = findings(spec, spec_file, readme, sections, pattern, known, scopes)
    if was_text.strip() and was_text != now_text and not args.all:
        had = findings(was, spec_file, readme, sections, pattern, known, scopes)
        found = {group: [finding for finding in lines if finding not in had[group]] for group, lines in found.items()}

    lines = []
    for title, group in found.items():
        if group:
            lines += [title, *(f"- {finding}" for finding in group)]
    lines = lines or ["No finding."]
    shown = {rule for other in [spec, *others] for cells in other["scenarios"].values() for rule in named(cells)}
    bare = [rule for rule, text in spec["rules"].items() if flat(text) != flat(was["rules"].get(rule, "")) and rule not in shown]
    if bare:
        lines += ["", "To judge: added or changed rules no scenario names: " + ", ".join(bare) + "."]
    if was_text.strip():
        changed = [rule for rule in {**was["rules"], **spec["rules"]} if flat(spec["rules"].get(rule, "")) != flat(was["rules"].get(rule, ""))]
        cited = citing(spec_file, readme, args.base, changed) if changed else []
        if cited:
            lines += ["", "To read: rules the change leaves alone, each citing a rule it changes: " + ", ".join(cited) + "."]
    return lines


def scenarios(args: argparse.Namespace) -> list[str]:
    """How many scenarios the change adds or changes, over every spec given."""
    counts = {}
    for name in args.specs:
        spec_file = Path(name)
        if not spec_file.is_file():
            raise Unreadable(f"{name} is not a file")
        spec = parse(spec_file.read_text(encoding="utf-8", errors="replace"))["scenarios"]
        was = parse(before(spec_file, args.base))["scenarios"]
        counts[spec_file.name] = sum(was.get(scenario) != cells for scenario, cells in spec.items())
    total = sum(counts.values())
    if not total:
        return ["No scenario added or changed."]
    held = {name: count for name, count in counts.items() if count}
    lines = [f"{total} scenario{'' if total == 1 else 's'} added or changed, in {len(held)} spec{'' if len(held) == 1 else 's'}: "
             + ", ".join(f"{name} {count}" for name, count in held.items()) + "."]
    if total > SCENARIOS_AT_MOST:
        lines.append("Propose to the owner a split of the task by behaviour, each part keeping its refusals and its losses of data. "
                     "Not a finding: none is merged or dropped to fit.")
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
    one.add_argument("--scopes", default="frontend,backend,frontend + backend", metavar="<a,b>")
    one.add_argument("--base", metavar="<commit>")
    one.add_argument("--all", action="store_true", help="also the findings the spec had before the change")
    count = kinds.add_parser("scenarios", help="how many scenarios the change adds or changes")
    count.add_argument("specs", nargs="+", metavar="<spec>")
    count.add_argument("--base", metavar="<commit>")
    two = kinds.add_parser("tests", help="the places that name each rule and scenario")
    two.add_argument("spec")
    two.add_argument("ids", nargs="*", metavar="<ID>")
    args = parser.parse_args(argv)
    try:
        lines = {"lint": lint, "scenarios": scenarios, "tests": tests}[args.kind](args)
    except Unreadable as unreadable:
        print(f"spec-check: {unreadable}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
