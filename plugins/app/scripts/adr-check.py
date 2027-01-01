#!/usr/bin/env python3
"""adr-check.py — what a script can decide about a folder of ADRs, so no agent decides it by reading.

  adr-check.py [<readme>] [--sections <a,b>] [--statuses <a,b>] [--all]
      the findings of `app:adr-reviewer` that need no judgement, one per line, against
      ADR numbers, under the reviewer's own groups:
        A  a first line that is not `# ADR {NNN} — {Title}` (or `ADR-{NNN}:`) 🔴; a section missing 🔴; a
           number no ADR has, below the last one, that the README does not name 🟡
        C  a status that is none of those allowed 🔴; a supersedes link, in either direction, naming an ADR that does not exist or
           whose status does not point back 🔴; a `Date` in the future, or before the
           ADR's of the number just below 🟡
        D  no index while ADRs exist 🔴; an ADR missing from it 🔴; a row for an ADR that
           does not exist 🔴; a row whose status differs from the file's 🟡; an index
           that is not the table `ADR | Title | Status` 🔵
      then, for the reviewer, the ADRs whose date or status could not be read, and so
      are not checked.

What the README defines is given by the agent, which reads it; the defaults:
  --sections  `Context,Decision,Consequences`, the `##` sections every ADR has
  --statuses  none: what a status may begin with beside `Accepted`, `Accepted —
              supersedes ADR-{NNN}` and `Superseded by ADR-{NNN}`

`<readme>` is the project's ADR README, default `docs/adr/README.md`. Its folder holds the
ADRs: the files named `{NNN}-{slug}.md`. The index is the README's table whose rows name
`ADR-{NNN}` in their first cell. Of an ADR the script reads the lines `Date` and `Status`,
bold or not, in a list or not, or the first line of a section `## Status` or `## Date`.

A status points at another ADR by `supersedes ADR-{NNN}` (several allowed) or `Superseded
by ADR-{NNN}`; what else it says is the README's and the reviewer's. An ADR that is itself
superseded no longer says what it superseded: no link back is asked of it. A row's status
is the file's when both begin with the same words, up to a dash or a parenthesis, and
name the same ADRs: a note after the status (`Accepted (owner-asked)`) is the README's.
A row's title is the reviewer's to compare: an index may shorten it.

Only the findings the change brings are printed: one the folder had where the branch left
`main` is not the change's. `--all` prints those too. A folder that is new, the same as
then, or not under git has every finding printed.

It reads the files and git, and writes nothing. Exit codes: 0 it ran, the findings or "No
finding." printed; 2 usage error, or a README that cannot be read.
"""

import argparse
import datetime
import re
import subprocess
import sys
from pathlib import Path

FILE = re.compile(r"(\d{3,})-.+\.md")
SECTION = re.compile(r"##\s+(Date|Status)\s*$", re.I)
LINE = r"[-*\s]*\**{}\**\s*:\**\s*(.+)"
DATE, STATUS = re.compile(LINE.format("Date"), re.I), re.compile(LINE.format("Status"), re.I)
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
REF = re.compile(r"ADR[- ](\d+)")
SUPERSEDES = re.compile(r"\bsupersedes\b(.*)", re.I)
SUPERSEDED = re.compile(r"\bsuperseded\s+by\b(.*)", re.I)
ADRS = r"ADR[- ]\d+(?:(?:\s*,\s*|\s+and\s+)ADR[- ]\d+)*"
NOTE = r"(?:\s*\([^()]*\))?"
GROUPS = ("A — Structure", "C — Status and supersedes", "D — Index")


def label(number: int) -> str:
    return f"ADR-{number:03d}"


def refs(text: str) -> list[int]:
    return [int(number) for number in REF.findall(text)]


def state(status: str) -> tuple[str, frozenset[int]]:
    """What a status says before its dash or its parenthesis, and the ADRs it names."""
    return " ".join(re.split(r"\s[—–-]\s|\s\(", status)[0].lower().split()), frozenset(refs(status))


def cells(row: str) -> list[str]:
    return [cell.strip() for cell in row.strip().strip("|").split("|")]


def findings(files: dict[str, str], readme: str, today: str, sections: list[str], statuses: list[str]) -> tuple[dict[str, list[str]], list[str]]:
    """The findings of one state of the folder, by group, and what could not be read."""
    a, c, d, unread = [], [], [], []
    others = "".join(rf"|{re.escape(one)}\b.*" for one in statuses)
    allowed = re.compile(rf"(?:Accepted|(?:Accepted\s+[—–-]\s+supersedes|Superseded\s+by)\s+{ADRS}){NOTE}{others}", re.I)
    adrs = {}
    for name in sorted(files):
        if name == readme or not (match := FILE.fullmatch(name)):
            continue
        adr, section = {"date": None, "status": None}, None
        for line in files[name].splitlines():
            if heading := SECTION.match(line):
                section = heading.group(1).lower()
            elif section and line.strip():
                if adr[section] is None:
                    day = DAY.search(line)
                    adr[section] = line.strip() if section == "status" else day and day.group(0)
                section = None
            elif adr["date"] is None and (date := DATE.match(line)) and (day := DAY.search(date.group(1))):
                adr["date"] = day.group(0)
            elif adr["status"] is None and (status := STATUS.match(line)):
                adr["status"] = status.group(1).strip()
        adrs[int(match.group(1))] = adr
        first = next((line for line in files[name].splitlines() if line.strip()), "")
        if not re.match(rf"# ADR[ -]{match.group(1)}(?: —|:) \S", first):
            a.append(f"🔴 {label(int(match.group(1)))} — its first line is not `# ADR {match.group(1)} — {{Title}}`")
        for section in sections:
            if not re.search(rf"^##\s+{re.escape(section)}\s*$", files[name], re.M | re.I):
                a.append(f"🔴 {label(int(match.group(1)))} — no section `## {section}`")
        missing = [what for what in ("date", "status") if adr[what] is None]
        if missing:
            unread.append(f"{label(int(match.group(1)))} — no {' and no '.join(missing)} read")

    for number, adr in adrs.items():
        status = adr["status"] or ""
        if status and not allowed.fullmatch(re.sub(r"[*_`]|\[(ADR[^\]]*)\]\([^)]*\)", r"\1", status).strip().rstrip(".")):
            c.append(f"🔴 {label(number)} — its status is none of those allowed: `{status}`")
        newer, older = SUPERSEDED.search(status), None if SUPERSEDED.search(status) else SUPERSEDES.search(status)
        for other in refs(newer.group(1)) if newer else []:
            back = SUPERSEDES.search(adrs.get(other, {}).get("status") or "")
            if other not in adrs:
                c.append(f"🔴 {label(number)} — superseded by {label(other)}, which does not exist")
            elif not SUPERSEDED.search(adrs[other]["status"] or "") and (not back or number not in refs(back.group(1))):
                c.append(f"🔴 {label(number)} — superseded by {label(other)}, whose status does not say it supersedes {label(number)}")
        for other in refs(older.group(1)) if older else []:
            back = SUPERSEDED.search(adrs.get(other, {}).get("status") or "")
            if other not in adrs:
                c.append(f"🔴 {label(number)} — supersedes {label(other)}, which does not exist")
            elif not back or number not in refs(back.group(1)):
                c.append(f"🔴 {label(number)} — supersedes {label(other)}, whose status does not say it is superseded by {label(number)}")
        if adr["date"] and adr["date"] > today:
            c.append(f"🟡 {label(number)} — dated {adr['date']}, in the future")
        below = max((other for other in adrs if other < number and adrs[other]["date"]), default=None)
        if adr["date"] and below is not None and adr["date"] < adrs[below]["date"]:
            c.append(f"🟡 {label(number)} — dated {adr['date']}, before {label(below)}'s {adrs[below]['date']}")

    for number in range(1, max(adrs, default=0)):
        if number not in adrs and not re.search(rf"(?<!\d)0*{number}(?!\d)", " ".join(re.findall(r"ADR[- ]\d+", files.get(readme) or ""))):
            a.append(f"🟡 {label(number)} — no such ADR, and the README does not say it was removed")

    rows, header, lines = {}, None, (files.get(readme) or "").splitlines()
    for index, line in enumerate(lines):
        if line.lstrip().startswith("|") and (named := REF.search(cells(line)[0])):
            rows.setdefault(int(named.group(1)), cells(line))
            if header is None and index >= 2:
                header = [cell.lower() for cell in cells(lines[index - 2])]
    if adrs and not rows:
        d.append("🔴 no index: the README holds no table whose rows name `ADR-{NNN}`")
    if rows:
        usual = header == ["adr", "title", "status"]
        if not usual:
            d.append("🔵 the index is not the table `ADR | Title | Status`")
        for number in sorted(adrs.keys() - rows.keys()):
            d.append(f"🔴 {label(number)} — missing from the index")
        for number, row in sorted(rows.items()):
            if number not in adrs:
                d.append(f"🔴 {label(number)} — a row of the index, and no such ADR")
            elif usual and len(row) >= 3:
                adr = adrs[number]
                if adr["status"] is not None and state(row[2]) != state(adr["status"]):
                    d.append(f"🟡 {label(number)} — the index says `{row[2]}`, the file `{adr['status']}`")
    return dict(zip(GROUPS, (a, c, d))), unread


def before(folder: Path) -> dict[str, str] | None:
    """The folder's files where the branch left `main`, or nothing when git has none."""

    def git(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(folder), *args], capture_output=True, check=False)

    fork = git("merge-base", "HEAD", "main")
    if fork.returncode != 0:
        return None
    commit = fork.stdout.decode().strip()
    names = git("ls-tree", "--name-only", commit, "./")
    if names.returncode != 0:
        return None
    files = {}
    for name in names.stdout.decode("utf-8", errors="replace").splitlines():
        if name.endswith(".md"):
            blob = git("cat-file", "blob", f"{commit}:./{name}")
            if blob.returncode == 0:
                files[name] = blob.stdout.decode("utf-8", errors="replace")
    return files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="adr-check.py", description="What a script can decide about a folder of ADRs.")
    parser.add_argument("readme", nargs="?", default="docs/adr/README.md")
    parser.add_argument("--all", action="store_true", help="also the findings the folder had before the change")
    parser.add_argument("--sections", default="Context,Decision,Consequences", metavar="<a,b>")
    parser.add_argument("--statuses", default="", metavar="<a,b>")
    args = parser.parse_args(argv)
    given = [[one.strip() for one in text.split(",") if one.strip()] for text in (args.sections, args.statuses)]
    readme = Path(args.readme)
    if not readme.parent.is_dir():
        print(f"adr-check: {readme.parent} is not a folder", file=sys.stderr)
        return 2
    files = {path.name: path.read_text(encoding="utf-8", errors="replace") for path in sorted(readme.parent.glob("*.md"))}
    today = datetime.date.today().isoformat()
    found, unread = findings(files, readme.name, today, *given)
    was = before(readme.parent)
    if was and was != files and not args.all:
        had, had_unread = findings(was, readme.name, today, *given)
        found = {group: [finding for finding in lines if finding not in had[group]] for group, lines in found.items()}
        unread = [one for one in unread if one not in had_unread]
    lines = []
    for title, group in found.items():
        if group:
            lines += [title, *(f"- {finding}" for finding in group)]
    print("\n".join(lines or ["No finding."]))
    if unread:
        print("\nNot read:\n" + "\n".join(f"- {one}" for one in unread))
    return 0


if __name__ == "__main__":
    sys.exit(main())
