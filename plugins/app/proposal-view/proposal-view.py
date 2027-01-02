#!/usr/bin/env python3
"""proposal-view.py — one page the owner reads before a gate asks for the yes.

  proposal-view.py mocks --out <page> <folder>...
      the mocks of design proposals. Each <folder> is what `/app:design-proposal` leaves:
      `<name>-<light|dark>-<state>.png`, a state's current image as `<state>-current`,
      the note `<id>.md`, and the capture's `<name>.marks.json` if it marked anything. A
      folder is one proposal; a folder holding several notes, none named as the folder,
      is one proposal per name. A note names its proposal and is not shown.
  proposal-view.py diff --out <page> [--first <heading>] [--for <tickets>] [--images <image>]... <folder>...
      the change each <folder> under git holds against its HEAD, new files included. A
      Markdown file that holds rules shows side by side, by rule: one row per changed, new
      or removed rule, before on the left, after on the right, the changed words marked.
      Any other file shows by section heading, its changed lines one under the other. A
      folder inside a checkout shows that folder's change only.
  proposal-view.py rules [--out <page>] [--since <ref>] [--for <tickets>] [--keys]
      the project's rules documents and its ADRs, for the gate of a rule or an ADR (loop
      § 2): their change against the commit the branch left <ref> at (default HEAD: what
      is not committed), by rule, as `diff` shows a spec's. The rules documents are those
      `review.rules` of `.claude/daneel.json` names for a lane, the spec's aside, which
      has its own gate; the ADRs are the Markdown files of the folder of the `adr` lane's
      first document (default `docs/adr`). It prints what waits for the owner's yes, one
      line each: a rule's ID that appears or goes, a line added to a list of what is not
      a finding, an ADR file added or removed. Each side is read with its own settings: a document
      the branch stops naming loses its rules, one it renames keeps them. A changed
      rule's text waits for nothing: the batch's end shows it. With `--keys` it prints nothing else than each one's key, for
      `merge.py`: the ID, `not a finding` and six characters of its own for each line, the ADR's file name; an ADR git does not
      track is then left out, being no part of the pull request. Without `--out` no page
      is written.
  proposal-view.py design --out <page> <design>
      where the code of a batch's tickets goes, for the software design gate: per ticket
      one sentence, the folders as they are today, then as they would be, one tree per
      answer where there is a choice, one under the other. <design> is the JSON document
      `design_view.py` describes; the files, their lines and their ceilings are read from
      the checkout it is run from.
  proposal-view.py report --out <page> [--audit <text>] [--summary <text>] [--rules] <figures>
      a batch's end, for `/app:run-batch`. <figures> is the JSON document the batch-end
      audit's measure writes; <text> is the audit's Markdown, as posted. The page holds
      three parts in this order. 1, the report: the batch's figures beside the batch
      before's, the backlog, the issues created and closed, the pull requests merged, the
      reviewers' findings by lane with their grades, the tools the usage log saw, the
      guides' lengths, what is left at the end. 2, the audit's `## Open questions`. 3, its
      `## Filed elsewhere` and `## Proposed`. The audit's other sections are folded under
      them. Every figure is read from <figures>; one the document does not hold says so.
      With `--rules`, a fourth part ends the page: every rule and ADR changed since the
      commit `HEAD` was at when the batch before ended, the moment <figures> gives as
      `current.since`. Where the checkout holds no such commit, the part says so.
      `--summary <text>` opens the page with what the owner reads, all the rest folded
      after it: the Markdown's sections (`## What a user will notice`, `## Possible
      tickets` and `## Repository`, required; `## To look at`, `## Other questions`), five figures
      counted here, the issues opened and closed since the measure, which GitHub is asked for,
      and what is left in the repository.
      The page is read and answered in chat; it is no record: the audit's issue is.

A rule is known by its ID: capital letters, a hyphen, digits (`ORD-120`), or one to four
capital letters then digits and nothing after (`B44`, not `E2E`), in the bold
title that begins a paragraph (`**ORD-120 — Title**`) or a list's item (`- **BE-39** …`),
or in the first cell of a table row.
A rule's ID may end in a letter (`ORD-120A`). A scenario's ID is a trigram, `-S` and a
number (`ORD-S1`); a former example's, its rule's, `-E` and a number (`ORD-120-E1`).
A rule runs to the next rule, table of rules or heading. What sits outside any rule (a
paragraph, a heading, a table's header) is paired with its nearest like on the other side.
A rule is shown for reading: hard-wrapped lines joined, its title on a line of its own,
one sentence per line when a line is long, bold, italics, code and bullets drawn, a table
row as a small table under its table's header.

A diagram is a file of Mermaid text (`.mmd`, `.mermaid`). The page shows it before any
other file, drawn, before beside after: it then holds Mermaid's bundle (`mermaid.min.js`,
beside this script) and the browser draws each diagram from its text. A `\n` in a label
is drawn as a line break, and a label wraps at 440 pixels, a sequence diagram's note at
its participants. One the browser cannot draw shows its text.

`--first <heading>` names the section that holds a spec's scenarios: the table rows under
it whose first cell is an ID. The page is then the owner's review, by ticket (a folder
each, in the order of `--for`; its title is asked of GitHub, and left out when it does not
answer): its scenarios that are not as HEAD has them, one block each, with its status
(new, changed, removed), its steps on the left, its result on the right. A changed part
shows what it held, struck, above what it holds. The column headed `Rules` is the
reviewer's: it shows only where it changed. `--images <image>`, once per image, shows a
mock's image above the scenarios of its ticket, which its folder or the start of its name
says. Everything else ends the page, folded, by ticket and file, under a line that counts it.

The page is one HTML file with everything in it (images as `data:` URIs, styles inline,
Mermaid's bundle when it shows a diagram, its only script): it reads no file beside it and
fetches nothing. Without `--first`, a spec change's key points come first: what changed
and where. The
mocks page opens on the first proposal: its states, a missing image named beside its
state; a state's current image stands beside the proposed one where both fit at their own
width, above it where they do not. What the capture marked is drawn over the images, which
stay as captured: a red outline around what the proposal adds, on the proposed image; a
red outline and a cross over what it removes, on the current one. The script reads the
folders and git itself, so nothing the owner validates is retyped on the way.

The page's title, which a browser shows on its tab, says whose page it is: the project
(the repository the script is run from, by its `origin`, else by its folder; none outside
a checkout), the page's version from the second on, then `Mocks` and its proposals, or
`Spec` and the tickets `--for` gives (comma-separated; without it, its folders), as in
`acme · v2 · Mocks 870, 876`; a rules page's is `Rules` and its tickets; a report's is `Batch` and its two dates. The version is counted in the page's folder: one more than
the last page there with the same project, kind and tickets, and the same as that page
when what the two show is the same.

It prints the page's path, then whether the default browser was asked to open it: asked
is all it knows, so the line says to open the path by hand when no page shows. It asks no
browser when there is no display (Linux with no DISPLAY, WAYLAND_DISPLAY or BROWSER), and
says so.

Setting, key `proposal-view` of the `.claude/daneel.json` of the checkout it is run from:
`folder`, where the page is written under the name `--out` gives, for a machine whose
browser cannot read the scratchpad (a browser installed as a snap reads neither `/tmp`
nor a hidden folder of the home). A folder from `~` or `/`, outside the checkout; the
script deletes nothing there. Any other key is refused.

Exit codes: 0 the page is written, or `rules` without `--out` printed its lines; 1
refused or nothing to show, the reason printed; 2 usage error.
"""

import argparse
import base64
import difflib
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time
import webbrowser
from datetime import datetime
from pathlib import Path

PAGE = Path(__file__).with_name("page.html")
SETTINGS = {"folder"}
# What a page says of itself in its first lines, for the next page of the same subject to count from.
META = re.compile(r'<meta name="proposal-view" content="([^"]*)" data-version="(\d+)" data-body="([0-9a-f]*)">')
ASKED = ("the default browser was asked to open it, which is all that is known: if no page shows, the owner opens "
         "that path by hand; a browser that cannot read its folder needs `proposal-view.folder` in .claude/daneel.json")
SHARE = ("with the artifact tools, also give {page} as a private artifact, its next versions on the same one: its link goes before the "
         "question, and its comments are read before the answer is recorded; only the owner's are an answer")
MERMAID = Path(__file__).with_name("mermaid.min.js")
DIAGRAM = (".mmd", ".mermaid")  # files of Mermaid text
# Draws each diagram in place of its text; one that fails keeps its text, and says so.
# A `\n` in a label becomes the `<br/>` Mermaid draws in every diagram; a label wraps wide.
DRAW = """const diagrams = [...document.querySelectorAll(".diagram pre")];
for (const text of diagrams) {
  text.dataset.text = text.textContent;
  text.textContent = text.textContent.replaceAll("\\\\n", "<br/>");
}
mermaid.initialize({ startOnLoad: false, securityLevel: "strict", suppressErrorRendering: true,
  flowchart: { wrappingWidth: 440 }, state: { wrappingWidth: 440 }, sequence: { wrap: true },
  theme: (document.documentElement.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "")) === "dark" ? "dark" : "default" });
mermaid.run({ querySelector: ".diagram pre", suppressErrors: true }).finally(() => {
  for (const text of diagrams) {
    const drawn = text.querySelector("svg");
    if (!drawn) text.textContent = text.dataset.text;
    text.classList.add(drawn ? "drawn" : "failed");
  }
});"""
IMAGE = re.compile(r"(?P<name>.+?)-(?P<theme>light|dark)-(?P<state>.+)\.png")
THEMES = ("light", "dark")
HEADING = re.compile(r"(#{1,6})\s+(.*)")
TOKEN = re.compile(r"\s+|\w+|[^\w\s]")
NO_HEADING = "(before the first heading)"
CONTEXT = 3
ALIKE = 0.5  # two lines sharing at least this part of their words have the changed ones marked
# A rule's (`ORD-120`, `ORD-120A`), a former example's (`ORD-120-E1`), a scenario's (`ORD-S1`); a rules document's without a hyphen (`B44`).
RULE_ID = r"(?:[A-Z][A-Z0-9]*-(?:\d+[A-Za-z]?(?:-E\d+)?|S\d+)|[A-Z]{1,4}\d+)"
RULE = re.compile(rf"\*\*({RULE_ID})\b")  # a rule's bold title, at the start of a paragraph
ROW = re.compile(rf"\|\s*\**({RULE_ID})\**\s*\|")  # a rule's row in a table: its first cell
TITLE = re.compile(rf"(\*\*{RULE_ID}\b.*?\*\*)\s*[:.—–-]?\s+(?=\S)")  # `**ORD-120 — Title**: text`, `**B44** — text`
SEPARATOR = re.compile(r"\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?")  # a table's `| --- | --- |`
ITEM = re.compile(r"(\s*)(?:[-*] |\d+[.)] )")
TOP_ITEM = re.compile(r"(?:[-*] |\d+[.)] )")  # an item of the list itself, not of a list inside one
NOT_A_FINDING = re.compile(r"\bnot a finding\b", re.IGNORECASE)  # anywhere in a heading
NOT_A_FINDING_FIRST = re.compile(r"\W*not a finding\b", re.IGNORECASE)  # the words that begin a paragraph
FENCES = ("```", "~~~")
LONG = 160  # a line this long is shown one sentence per line
CODE = re.compile(r"`[^`\n]+`")
BOLD = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*")
ITALIC = re.compile(r"(?<![*\w])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![*\w])")
SENTENCE = re.compile(r'(?<=[a-z0-9)"”`\'*])([.;]|:(?= [A-Z]))[ ]+(?=[A-Z"“(*`«])')


class Refused(Exception):
    """The page is not written; the message says why."""


# ── What is shown: gathered here, displayed further down ────────────────────────────────


def gather_mocks(folders: list[Path]) -> list[dict]:
    """One entry per proposal: its id, its views with each state's images and their marks."""
    proposals = []
    for folder in folders:
        if not folder.is_dir():
            raise Refused(f"{folder} is not a folder")
        notes = [note.stem for note in sorted(folder.glob("*.md"))]
        marks: dict[str, list] = {}
        for file in sorted(folder.glob("*.marks.json")):
            marks.update(marks_of(file))
        names: dict[str, dict] = {}
        for file in sorted(folder.glob("*.png")):
            match = IMAGE.fullmatch(file.name)
            if not match:
                continue
            state, side = match["state"], "proposed"
            if state.endswith("-current"):
                state, side = state[: -len("-current")], "current"
            names.setdefault(match["name"], {}).setdefault(state, {}).setdefault(match["theme"], {})[side] = file
        if not names:
            raise Refused(f"{folder} holds no mock (<name>-<light|dark>-<state>.png)")
        name = folder.resolve().name
        if len(notes) > 1 and name not in notes:
            groups = [(one, {one: states}) for one, states in names.items()]
        else:
            groups = [(name if name in notes or not notes else notes[0], names)]
        proposals += [proposal(ident, views, marks) for ident, views in groups]
    return proposals


def marks_of(file: Path) -> dict[str, list]:
    """What the capture marked: per image, where each element sits, in parts of the image."""
    try:
        marks = json.loads(file.read_text(encoding="utf-8"))
    except ValueError as error:
        raise Refused(f"{file} is not JSON: {error}") from error
    part = lambda value: isinstance(value, (int, float)) and not isinstance(value, bool)  # noqa: E731
    if not isinstance(marks, dict) or not all(
            isinstance(rects, list) and all(isinstance(rect, list) and len(rect) == 4 and all(map(part, rect)) for rect in rects)
            for rects in marks.values()):
        raise Refused(f"{file} is not the capture's marks: per image, a list of [left, top, width, height]")
    return marks


def proposal(ident: str, names: dict, marks: dict[str, list]) -> dict:
    views = []
    for name, found in names.items():
        states = []
        for state, themes in found.items():
            changed = any("current" in sides for sides in themes.values())
            warnings = []
            for theme in THEMES:
                sides = themes.get(theme, {})
                if "proposed" not in sides:
                    warnings.append(f"no {theme} mock")
                if changed and "current" not in sides:
                    warnings.append(f"no {theme} image of the current state")
            states.append({
                "state": state,
                "kind": "changed" if changed else "new",
                "warnings": warnings,
                "themes": [{"theme": theme, **{side: themes.get(theme, {}).get(side) for side in ("current", "proposed")},
                            "marks": {side: marks.get(file.name, []) for side, file in themes.get(theme, {}).items()}}
                           for theme in THEMES],
            })
        views.append({"name": name, "states": states})
    return {"id": ident, "views": views}


def git(checkout: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(checkout), *args], capture_output=True)


def gather_diff(folders: list[Path], first: str | None = None) -> list[dict]:
    """One entry per folder: its changed files, each cut into the sections that change.
    With `first`, the rows of that section are marked to review, and its examples listed."""
    changes = []
    for folder in folders:
        top = git(folder, "rev-parse", "--show-toplevel")
        if top.returncode != 0:
            raise Refused(f"{folder} is not a folder under git")
        root = Path(os.fsdecode(top.stdout).rstrip("\n"))
        status = git(folder, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--", ".")
        if status.returncode != 0:
            raise Refused(f"{folder}: git status failed: {os.fsdecode(status.stderr).strip()}")
        entries, files = os.fsdecode(status.stdout).split("\0"), []
        while entries:
            entry = entries.pop(0)
            if not entry:
                continue
            now = before = entry[3:]
            if entry[0] in "RC":
                before = entries.pop(0)
            shown = git(root, "show", f"HEAD:{before}")
            old = shown.stdout if shown.returncode == 0 else None
            file = root / now
            new = file.read_bytes() if file.is_file() else None
            if old == new:
                continue
            files.append(changed_file(now, old, new, first))
        changes.append({"id": folder.resolve().name,
                        "files": sorted(files, key=lambda file: (file["diagram"] is None, file["path"]))})
    return changes


def rules_documents(settings: str | None) -> tuple[set[str], str]:
    """A project's rules documents and its ADR folder, from the `review.rules` of the text
    of its `.claude/daneel.json` (None: it has none): every document a lane names, the
    spec's aside, and the folder of the `adr` lane's first document (default `docs/adr`)."""
    try:
        held = json.loads(settings) if settings is not None else {}
    except ValueError as error:
        raise Refused(f".claude/daneel.json is not JSON: {error}") from error
    review = held.get("review", {}) if isinstance(held, dict) else {}
    lanes = review.get("rules", {}) if isinstance(review, dict) else {}
    if not isinstance(lanes, dict) or not all(isinstance(named, list) and all(isinstance(path, str) for path in named) for named in lanes.values()):
        raise Refused("`review.rules` in .claude/daneel.json is not a list of documents per lane")
    documents = {path for lane, named in lanes.items() if lane != "spec" for path in named}
    return documents, Path(lanes["adr"][0]).parent.as_posix() if lanes.get("adr") else "docs/adr"


def entries(lines: list[str]) -> set[str]:
    """What a rules document says is not a finding, one text per line shown: what stands
    under a heading that says so, at any depth, a table's rows included; any paragraph
    that begins with the words, and the list it introduces when it ends with a colon; any
    item of a list that begins with them, a rule's list included."""
    def bare(text: str) -> str:
        return " ".join(ITEM.sub("", text, count=1).split())

    found, introduced = set(), False
    for block in blocks(lines):
        if block["label"] == "heading":
            introduced = False
            continue
        first = block["shows"][0][0] if block["shows"] else None
        a_list = block["label"] == "text" and first == "item"
        begins = block["label"] == "text" and first == "text" and NOT_A_FINDING_FIRST.match(block["text"])
        if NOT_A_FINDING.search(block["heading"]) or (introduced and a_list):
            found |= {bare(text) for _, text in block["shows"] if text.strip() and not SEPARATOR.fullmatch(text.strip())}
        elif begins and any(kind == "item" for kind, _ in block["shows"]):  # the paragraph and its list, with no blank line between
            found |= {bare(text) for _, text in block["shows"] if text.strip()}
        elif begins:
            found.add(" ".join(block["text"].split()))
        else:
            found |= {bare(text) for kind, text in block["shows"] if kind == "item" and NOT_A_FINDING_FIRST.match(bare(text))}
        introduced = (introduced and a_list) or (bool(begins) and block["text"].rstrip().endswith(":"))  # a loose list is a block per item
    return found


def gather_rules(since: str | None, tracked: bool = False) -> tuple[list[dict], list[tuple[str, str, str, str]]]:
    """The change of the project's rules documents and ADRs against the commit the branch
    left `since` at (None: HEAD), as `gather_diff` gives a folder's; and what of it waits
    for the owner's yes, each (what happened, its key, its file, its text or "").

    Each side is read with its own settings: a document the branch stops naming loses its
    rules, and one it renames keeps them. With `tracked`, an ADR git does not track is not
    read: it is no part of what a pull request lands."""
    top = git(Path.cwd(), "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        raise Refused("the working directory is not under git")
    root, base = Path(os.fsdecode(top.stdout).rstrip("\n")), "HEAD"
    if since:
        shared = git(root, "merge-base", since, "HEAD")
        if shared.returncode != 0:
            raise Refused(f"{since} is no commit this branch shares: fetch it first")
        base = os.fsdecode(shared.stdout).strip()

    def before(path: str) -> bytes | None:
        shown = git(root, "show", f"{base}:{path}")
        return shown.stdout if shown.returncode == 0 else None

    def now(path: str) -> bytes | None:
        return (root / path).read_bytes() if (root / path).is_file() else None

    def lines(text: bytes | None) -> list[str]:
        return (text or b"").decode("utf-8", errors="replace").splitlines()

    was = before(".claude/daneel.json")
    held = now(".claude/daneel.json")
    (old_documents, old_folder), (documents, folder) = (
        rules_documents(None if text is None else text.decode("utf-8", errors="replace")) for text in (was, held))
    listed = git(root, "ls-tree", "--name-only", "-z", base, "--", old_folder + "/")
    old_records = {path for path in os.fsdecode(listed.stdout).split("\0") if path.endswith(".md")}
    records = {f"{folder}/{file.name}" for file in (root / folder).glob("*.md") if file.is_file()}
    if tracked:
        records &= {path for path in os.fsdecode(git(root, "ls-files", "-z", "--", folder + "/").stdout).split("\0")}
    files = [changed_file(path, before(path), now(path))
             for path in sorted(old_documents | documents | old_records | records) if before(path) != now(path)]
    def moved(old: dict[str, set], new: dict[str, set]) -> tuple[list, list]:
        """What each document gained and lost, as (path, one): what left a document and
        stands in another was moved, so it is neither; what is copied to another is gained."""
        gained = [(path, one) for path, held in new.items() for one in held - old.get(path, set())]
        lost = [(path, one) for path, held in old.items() for one in held - new.get(path, set())]
        arrived, left = {one for _, one in gained}, {one for _, one in lost}
        return [(path, one) for path, one in gained if one not in left], [(path, one) for path, one in lost if one not in arrived]

    def a_record(path: str) -> bool:
        return Path(path).name.lower() != "readme.md"

    added, gone = moved({Path(path).name: {Path(path).name} for path in old_records if a_record(path)},
                        {Path(path).name: {Path(path).name} for path in records if a_record(path)})
    waits = [("created", name, f"{folder}/{name}", "") for name, _ in added] + [("removed", name, f"{old_folder}/{name}", "") for name, _ in gone]
    old_ids, ids, old_entries, new_entries = {}, {}, {}, {}
    # The ADR folder's README is a rules document when a lane names it: only the ADRs themselves are left out.
    for held, said, paths, read in ((old_ids, old_entries, old_documents - set(filter(a_record, old_records)), before),
                                    (ids, new_entries, documents - set(filter(a_record, records)), now)):
        for path in sorted(paths):
            text = lines(read(path))
            said[path] = entries(text)
            held[path] = {block["id"] for block in blocks(text) if block["id"]}
    created, removed = moved(old_ids, ids)
    waits += [("created", ident, path, "") for path, ident in created] + [("removed", ident, path, "") for path, ident in removed]
    # Each line has its own key: one added after the owner's yes on another is not validated by it.
    waits += [("created", "not a finding " + hashlib.sha1(said.encode("utf-8")).hexdigest()[:6], path, said) for path, said in moved(old_entries, new_entries)[0]]
    return [{"id": "Rules and ADRs", "files": files}], sorted(waits, key=lambda wait: (wait[2], wait[0], bool(wait[3]), wait[3] or wait[1]))


def render_batch_rules(since: object) -> str:
    """Part 4 of a batch's page: every rule and ADR changed since the commit HEAD was at
    when the batch before ended, at the moment `since`; or why that cannot be shown."""
    if not moment(since):
        return '<p class="none">The figures give no moment for the batch end before: the rules are not compared.</p>'
    held = git(Path.cwd(), "rev-list", "-1", f"--before={since}", "HEAD")
    start = os.fsdecode(held.stdout).strip()
    if held.returncode != 0 or not start:
        return f'<p class="none">This checkout holds no commit from before {esc(day(since))}, the batch end before: the rules are not compared.</p>'
    changes, _ = gather_rules(start)
    return render_diff(changes) if changes[0]["files"] else '<p class="none">No rules document and no ADR changed.</p>'


def waiting(waits: list[tuple[str, str, str, str]]) -> list[str]:
    """What waits for the owner's yes, one line each, or the line that says nothing does."""
    if not waits:
        return ["Nothing waits for the owner's yes: no rule and no ADR is created or removed."]
    return ["Waits for the owner's yes (loop § 2):",
            *(f"  {what} {key}, {path}" + (f": {text}" if text else "") for what, key, path, text in waits)]


def changed_file(path: str, old: bytes | None, new: bytes | None, first: str | None = None) -> dict:
    file = {"path": path, "status": "added" if old is None else "removed" if new is None else "changed",
            "sections": [], "rules": [], "first": False, "section": False, "examples": None, "binary": False, "diagram": None}
    if b"\0" in (old or b"") + (new or b""):
        return file | {"binary": True}
    if path.endswith(DIAGRAM):
        return file | {"diagram": {side: None if text is None else text.decode("utf-8", errors="replace")
                                   for side, text in (("before", old), ("after", new))}}
    before = (old or b"").decode("utf-8", errors="replace").splitlines()
    after = (new or b"").decode("utf-8", errors="replace").splitlines()
    rules = rule_rows(before, after) if path.endswith(".md") else []
    for row in rules:
        row["review"] = under(row["heading"], first)
    has = bool(rules) and any(under(heading, first) for heading in headings(before) + headings(after))
    return file | {"sections": [] if rules else sections(before, after), "rules": rules,
                   "first": bool(rules) and first is not None, "section": has,
                   "examples": examples(before, after, first) if has else {"header": [], "rows": []}}


def under(heading: str, first: str | None) -> bool:
    """Whether that place in a file is in the section named `first`, or under it."""
    return first is not None and first.strip().casefold() in (part.casefold() for part in heading.split(" › "))


def headings(lines: list[str]) -> list[str]:
    """For each line, the headings it sits under, outermost first."""
    under, stack, fenced = [], [], False
    for line in lines:
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        match = None if fenced else HEADING.match(line)
        if match:
            stack = [(level, text) for level, text in stack if level < len(match[1])]
            stack.append((len(match[1]), match[2].strip()))
        under.append(" › ".join(text for _, text in stack) or NO_HEADING)
    return under


def marked(old: str, new: str) -> tuple[list, list]:
    """The two lines as (text, changed) pieces; a pair too unlike is left whole."""
    a, b = TOKEN.findall(old), TOKEN.findall(new)
    words = [[token for token in line if token[0].isalnum() or token[0] == "_"] for line in (a, b)]
    if difflib.SequenceMatcher(None, *words, autojunk=False).ratio() < ALIKE:
        return [(old, False)], [(new, False)]
    matcher = difflib.SequenceMatcher(None, a, b, autojunk=False)
    left, right = [], []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if a[i1:i2]:
            left.append(("".join(a[i1:i2]), tag != "equal"))
        if b[j1:j2]:
            right.append(("".join(b[j1:j2]), tag != "equal"))
    return left, right


def sections(before: list[str], after: list[str]) -> list[dict]:
    """The file's change by section: a removed line sits under the old file's heading,
    any other under the new file's. A section holding only context lines is left out."""
    was, now = headings(before), headings(after)
    found: dict[str, dict] = {}

    def put(heading: str, kind: str, pieces: list, group: int) -> None:
        section = found.setdefault(heading, {"heading": heading, "added": 0, "removed": 0, "lines": [], "group": group})
        if section["group"] != group:
            section["lines"].append(("gap", []))
            section["group"] = group
        section["lines"].append((kind, pieces))
        section["added"] += kind == "add"
        section["removed"] += kind == "del"

    matcher = difflib.SequenceMatcher(None, before, after, autojunk=False)
    for group, opcodes in enumerate(matcher.get_grouped_opcodes(CONTEXT)):
        for tag, i1, i2, j1, j2 in opcodes:
            if tag == "equal":
                for j in range(j1, j2):
                    put(now[j], "same", [(after[j], False)], group)
                continue
            pairs = min(i2 - i1, j2 - j1) if tag == "replace" else 0
            both = [marked(before[i1 + k], after[j1 + k]) for k in range(pairs)]
            for k, i in enumerate(range(i1, i2)):
                put(was[i], "del", both[k][0] if k < pairs else [(before[i], False)], group)
            for k, j in enumerate(range(j1, j2)):
                put(now[j], "add", both[k][1] if k < pairs else [(after[j], False)], group)
    return [{key: value for key, value in section.items() if key != "group"}
            for section in found.values() if section["added"] or section["removed"]]


def paragraphs(lines: list[str]) -> list[tuple[str, list[str]]]:
    """The file's paragraphs, each ("heading", [line]) or ("text", lines): blank lines part
    them, except inside a code fence."""
    found, current, fenced = [], [], False
    for line in lines:
        fence = line.lstrip().startswith(FENCES)
        plain = not fenced and not fence
        fenced = fenced != fence
        if plain and (not line.strip() or HEADING.match(line)):
            if current:
                found.append(("text", current))
            current = []
            if line.strip():
                found.append(("heading", [line]))
            continue
        current.append(line)
    if current:
        found.append(("text", current))
    return found


def blocks(lines: list[str]) -> list[dict]:
    """The file as blocks, in reading order: a rule, a rule's row in a table, a heading, or
    any other paragraph. A block has a rule's `id` or None, the `heading` it sits under,
    the lines it `shows` as (kind, text), and `text`, what makes it the same or changed."""
    found, stack, rule = [], [], None

    def add(ident: str | None, label: str, shows: list, text: str | None = None) -> dict:
        block = {"id": ident, "label": label, "heading": " › ".join(text for _, text in stack) or NO_HEADING,
                 "shows": shows, "text": "\n".join(line for _, line in shows) if text is None else text}
        found.append(block)
        return block

    for kind, para in paragraphs(lines):
        if kind == "heading":
            match = HEADING.match(para[0])
            stack = [(level, text) for level, text in stack if level < len(match[1])]
            stack.append((len(match[1]), match[2].strip()))
            rule = None
            add(None, "heading", [("title", para[0].strip())])
            continue
        match = RULE.match(para[0])
        if match:
            rule = add(match[1], match[1], [])
            rule["lines"] = list(para)
            continue
        held = {index for index, line in enumerate(para) if ITEM.match(line) and RULE.match(ITEM.sub("", line, count=1))}
        if held:  # a list that holds rules: one block per item of the list, and per item inside one that is a rule
            cuts = sorted(held | {index for index, line in enumerate(para) if TOP_ITEM.match(line)})
            if cuts[0]:
                add(None, "text", for_reading(para[:cuts[0]]))
            for start, end in zip(cuts, [*cuts[1:], len(para)]):
                first = ITEM.sub("", para[start], count=1) if start in held else para[start]
                match = RULE.match(first)
                if match:
                    rule = add(match[1], match[1], [])
                    rule["lines"] = [first, *para[start + 1:end]]
                else:
                    rule = None
                    add(None, "text", for_reading(para[start:end]))
            continue
        rows = [ROW.match(line.strip()) for line in para]
        if all(line.lstrip().startswith("|") for line in para) and any(rows):
            header = [line.strip() for line in para[:2]] if len(para) > 1 and SEPARATOR.fullmatch(para[1].strip()) else []
            body = [(line.strip(), row) for line, row in list(zip(para, rows))[len(header):]]
            rest = [line for line, row in body if not row]
            if header or rest:
                add(None, "table", [("row", line) for line in header + rest])
            for line, row in body:
                if row:
                    add(row[1], row[1], [("row", text) for text in header + [line]], line)
            rule = None
            continue
        if rule and not NOT_A_FINDING_FIRST.match(para[0]):
            rule["lines"] += ["", *para]
        else:  # a paragraph that says what is not a finding is no part of the rule above it
            rule = None
            add(None, "text", for_reading(para))
    for block in found:
        if "lines" in block:
            block["shows"] = for_reading(block.pop("lines"))
            block["text"] = "\n".join(line for _, line in block["shows"])
    return found


def for_reading(lines: list[str]) -> list[tuple[str, str]]:
    """A block's lines as they are shown, each (kind, text): hard-wrapped lines joined, so
    a paragraph, a list item and a table row are one line each; a rule's title on a line
    of its own; a long line as one sentence per line. A code fence is left as it is."""
    joined, fenced, open_line = [], False, False
    for line in lines:
        text = line.strip()
        fence = text.startswith(FENCES)
        if fenced or fence:
            joined.append(("code", line.rstrip()))
            fenced, open_line = fenced != fence, False
        elif not text:
            joined.append(("blank", ""))
            open_line = False
        elif ITEM.match(line):
            joined.append(("item", ("    " if line[:1] in " \t" else "") + text))
            open_line = True
        elif text.startswith("|"):
            joined.append(("row", text))
            open_line = False
        elif open_line:
            joined[-1] = (joined[-1][0], joined[-1][1] + " " + text)
        else:
            joined.append(("text", text))
            open_line = True
    if joined and joined[0][0] == "text":
        title = TITLE.match(joined[0][1])
        whole = RULE.match(joined[0][1]) and joined[0][1].endswith("**") and joined[0][1].count("**") == 2
        if title:
            joined[0:1] = [("title", title[1]), ("blank", ""), ("text", joined[0][1][title.end():])]
        elif whole:
            joined[0] = ("title", joined[0][1])
    shown = []
    for kind, text in joined:
        if kind not in ("text", "item") or len(text) < LONG:
            shown.append((kind, text))
            continue
        indent = ITEM.match(text)
        under = " " * (indent.end() if indent else 0)
        parts = SENTENCE.split(text[len(under):])
        sentences = [parts[0]]
        for k in range(1, len(parts) - 1, 2):
            sentences[-1] += parts[k]
            sentences.append(parts[k + 1])
        shown.append((kind, text[:len(under)] + sentences[0]))
        shown += [("more" if under else "text", under + sentence) for sentence in sentences[1:]]
    return shown


def changed_marks(old: str, new: str) -> tuple[list[bool], list[bool], bool]:
    """For each character of the two texts, whether it is part of the change; and whether
    the two are alike enough to be marked at all. White space alone is never marked."""
    a, b = TOKEN.findall(old), TOKEN.findall(new)
    left, right = [False] * len(old), [False] * len(new)
    words = [[token for token in side if token[0].isalnum() or token[0] == "_"] for side in (a, b)]
    if difflib.SequenceMatcher(None, *words, autojunk=False).ratio() < ALIKE:
        return left, right, False
    starts = [[0], [0]]
    for side, tokens in zip(starts, (a, b)):
        for token in tokens:
            side.append(side[-1] + len(token))
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        for marks, text, start, end in ((left, old, starts[0][i1], starts[0][i2]), (right, new, starts[1][j1], starts[1][j2])):
            while start < end and text[start].isspace():
                start += 1
            while end > start and text[end - 1].isspace():
                end -= 1
            marks[start:end] = [True] * (end - start)
    return left, right, True


def paired(before: list[dict], after: list[dict]) -> list[tuple[dict | None, dict | None]]:
    """Each block with its counterpart on the other side, in reading order. A rule pairs by
    its ID; what has none pairs with the same text, else with what took its place."""
    for side in (before, after):
        seen: dict[str, int] = {}
        for block in side:
            if block["id"]:
                seen[block["id"]] = seen.get(block["id"], 0) + 1
                block["key"] = (block["id"], seen[block["id"]])
    loose = [[block for block in side if not block["id"]] for side in (before, after)]
    matcher = difflib.SequenceMatcher(None, *[[block["text"] for block in side] for side in loose], autojunk=False)
    number = 0
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        old, new = loose[0][i1:i2], loose[1][j1:j2]
        if tag == "equal" or len(old) == len(new):
            couples = list(zip(old, new))
        else:  # each old one takes the next new one alike enough
            couples, at = [], 0
            for block in old:
                for k in range(at, len(new)):
                    if changed_marks(block["text"], new[k]["text"])[2]:
                        couples.append((block, new[k]))
                        at = k + 1
                        break
        for block in old + new:
            number += 1
            block["key"] = ("", number)
        for one, other in couples:
            other["key"] = one["key"]
    was = {block["key"]: block for block in before}
    now = {block["key"]: block for block in after}
    pairs = []
    matcher = difflib.SequenceMatcher(None, [block["key"] for block in before], [block["key"] for block in after], autojunk=False)
    for _, i1, i2, j1, j2 in matcher.get_opcodes():
        pairs += [(block, None) for block in before[i1:i2] if block["key"] not in now]
        pairs += [(was.get(block["key"]), block) for block in after[j1:j2]]
    return pairs


def rule_rows(before: list[str], after: list[str]) -> list[dict]:
    """The file's change by rule: one row per block that changed, is new or was removed,
    each side as (kind, text, marks) lines. Empty for a file that holds no rule, or whose
    blocks read the same on both sides: the file is then shown by section."""
    old, new = blocks(before), blocks(after)
    if not any(block["id"] for block in old + new):
        return []
    rows = []
    for was, now in paired(old, new):
        if was and now and was["text"] == now["text"]:
            continue
        texts = ["\n".join(line for _, line in block["shows"]) if block else "" for block in (was, now)]
        left, right, alike = changed_marks(*texts) if was and now else ([False] * len(texts[0]), [False] * len(texts[1]), True)
        sides = []
        for block, marks in ((was, left), (now, right)):
            lines, at = [], 0
            for kind, line in block["shows"] if block else []:
                lines.append((kind, line, marks[at:at + len(line)]))
                at += len(line) + 1
            sides.append(lines)
        rows.append({
            "label": (now or was)["label"], "heading": (now or was)["heading"],
            "status": "new" if not was else "removed" if not now else "changed" if alike else "rewritten",
            "before": sides[0], "after": sides[1], "table": is_row(now or was) or (now or was)["label"] == "table",
        })
    return rows


def is_row(block: dict) -> bool:
    """Whether the block is a table row that holds an ID."""
    return bool(block["id"]) and all(kind == "row" for kind, _ in block["shows"])


def examples(before: list[str], after: list[str], first: str) -> dict:
    """Every example of the file, changed or not: the table rows that hold an ID under the
    section `first`, in reading order, a removed one where it was. Each has its status
    against the other side and its cells but the ID's, as (text, marks), before and after.
    With them, the header of the first table that has one."""
    found, headers = {"header": [], "rows": []}, {}
    for was, now in paired(blocks(before), blocks(after)):
        block = now or was
        if not is_row(block) or not under(block["heading"], first):
            continue
        if len(block["shows"]) > 2:  # the row's table has a header: the file's as it is now, else as it was
            headers.setdefault(bool(now), [text for text, _ in cells(block["shows"][0][1], [False] * len(block["shows"][0][1]))])
        same = bool(was and now) and was["text"] == now["text"]
        texts = [[text for text, _ in cells(side["text"], [False] * len(side["text"]))][1:] if side else None for side in (was, now)]
        sides = [[(text, [False] * len(text)) for text in side] if side is not None else None for side in texts]
        for at in range(min(map(len, texts)) if was and now else 0):  # a cell's changed words are marked against that cell
            left, right, _ = changed_marks(texts[0][at], texts[1][at])
            sides[0][at], sides[1][at] = (texts[0][at], left), (texts[1][at], right)
        found["rows"].append({"label": block["label"], "heading": block["heading"], "before": sides[0], "after": sides[1],
                              "status": "new" if not was else "removed" if not now else "unchanged" if same else "changed"})
    found["header"] = headers.get(True) or headers.get(False) or []
    return found


# ── How it is displayed: one HTML page ──────────────────────────────────────────────────


def esc(text: str) -> str:
    return html.escape(text, quote=True)


MARKED = {"current": ("removed", "crossed: removed"), "proposed": ("added", "outlined: added")}


def image(file: Path | None, side: str = "proposed", rects: list | None = None) -> str:
    """The image as captured; what the capture marked in it is drawn over it, not in it."""
    if file is None:
        return '<span class="warn">missing</span>'
    data = base64.b64encode(file.read_bytes()).decode("ascii")
    shown = f'<img alt="{esc(file.name)}" src="data:image/png;base64,{data}">'
    if not rects:
        return shown
    boxes = "".join(f'<i class="mark {MARKED[side][0]}" style="left:{left:.2%};top:{top:.2%};width:{width:.2%};height:{height:.2%}"></i>'
                    for left, top, width, height in rects)
    return f'<span class="marked">{shown}{boxes}</span>'


def caption(side: str, rects: list) -> str:
    return side.capitalize() + (f" ({MARKED[side][1]})" if rects else "")


def count(number: int, word: str) -> str:
    return f"{number} {word}{'' if number == 1 else 's'}"


def render_mocks(proposals: list[dict]) -> str:
    """Each proposal in turn: its heading, its states. Nothing sums them up above."""
    detail = []
    for index, entry in enumerate(proposals, 1):
        detail.append(f'<h2 id="p{index}">{esc(entry["id"])}</h2>')
        for view in entry["views"]:
            if len(entry["views"]) > 1 or view["name"] != entry["id"]:
                detail.append(f'<h3>{esc(view["name"])}</h3>')
            for state in view["states"]:
                sides = ("current", "proposed") if state["kind"] == "changed" else ("proposed",)
                detail.append(f'<h4>{esc(state["state"])} — {state["kind"]}</h4>')
                if state["warnings"]:
                    detail.append('<ul class="warn">' + "".join(f"<li>{esc(warning)}</li>" for warning in state["warnings"]) + "</ul>")
                # A theme's images stand side by side where both fit at their own width, and
                # one under the other where they do not (`.sides`, page.html).
                detail.append('<section class="state">')
                for theme in state["themes"]:
                    detail.append(f'<div class="sides"><span class="theme">{theme["theme"]}</span>'
                                  + "".join(f"<figure><figcaption>{caption(side, theme['marks'].get(side))}</figcaption>"
                                            f"{image(theme[side], side, theme['marks'].get(side))}</figure>"
                                            for side in sides) + "</div>")
                detail.append("</section>")
    return "\n".join(detail)


def render_line(kind: str, pieces: list) -> str:
    if kind == "gap":
        return '<div class="gap">⋯</div>'
    tag = {"add": "ins", "del": "del"}.get(kind)
    text = "".join(f"<{tag}>{esc(piece)}</{tag}>" if changed and tag else esc(piece) for piece, changed in pieces)
    sign = {"add": "+", "del": "-", "same": " "}[kind]
    return f'<div class="{kind}">{sign} {text}</div>'


def marked_text(text: str, marks: list[bool], tag: str) -> str:
    """The text as it is, its changed characters marked."""
    out, at = [], 0
    while at < len(text):
        end = at
        while end < len(text) and marks[end] == marks[at]:
            end += 1
        out.append(f"<{tag}>{esc(text[at:end])}</{tag}>" if marks[at] else esc(text[at:end]))
        at = end
    return "".join(out)


BREAK = re.compile(r"&lt;br\s*/?&gt;", re.IGNORECASE)  # `<br>` once escaped: a cell's line break


def inline(text: str, marks: list[bool], tag: str) -> str:
    """One line with its Markdown drawn (code, bold, italics, a `<br>` outside code as a
    line break) and its changed characters marked. A marker that changed marks what it
    holds; anything else is shown as text."""
    marks, style, hidden, masked = list(marks), [""] * len(text), [False] * len(text), list(text)
    for pattern, letter, width in ((CODE, "c", 1), (BOLD, "b", 2), (ITALIC, "i", 1)):
        for match in pattern.finditer("".join(masked)):
            start, end = match.span()
            edges, inner = [*range(start, start + width), *range(end - width, end)], range(start + width, end - width)
            for k in inner:
                marks[k] = marks[k] or any(marks[edge] for edge in edges)
                style[k] += letter
                if letter == "c":  # nothing inside code is a marker
                    masked[k] = "\0"
            for k in edges:
                hidden[k], masked[k] = True, "\0"
    out, at = [], 0
    while at < len(text):
        if hidden[at]:
            at += 1
            continue
        end = at
        while end < len(text) and not hidden[end] and (style[end], marks[end]) == (style[at], marks[at]):
            end += 1
        piece = esc(text[at:end])
        if "c" not in style[at]:
            piece = BREAK.sub("<br>", piece)
        if marks[at]:
            piece = f"<{tag}>{piece}</{tag}>"
        for letter, name in (("c", "code"), ("i", "em"), ("b", "strong")):
            if letter in style[at]:
                piece = f"<{name}>{piece}</{name}>"
        out.append(piece)
        at = end
    return "".join(out)


def cells(text: str, marks: list[bool]) -> list[tuple[str, list[bool]]]:
    """A table row's cells, each with its marks; a `|` in code or after a backslash parts none."""
    cuts, code = [], False
    for k, char in enumerate(text):
        if char == "`":
            code = not code
        elif char == "|" and not code and text[k - 1:k] != "\\":
            cuts.append(k)
    bounds = [-1, *cuts, len(text)]
    found = []
    for start, end in zip(bounds, bounds[1:]):
        start += 1
        while start < end and text[start].isspace():
            start += 1
        while end > start and text[end - 1].isspace():
            end -= 1
        found.append((text[start:end], marks[start:end]))
    return found[cuts[:1] == [0]:len(found) - (cuts[-1:] == [len(text) - 1])]


def render_side(lines: list, tag: str) -> str:
    """One side of a rule: its lines, a run of table rows as a small table."""
    if not lines:
        return '<span class="none">—</span>'
    out, rows = [], []

    def table() -> None:
        if not rows:
            return
        out.append('<table class="cells">')
        for index, (text, marks) in enumerate(rows):
            if SEPARATOR.fullmatch(text):
                continue
            name = "th" if index + 1 < len(rows) and SEPARATOR.fullmatch(rows[index + 1][0]) else "td"
            out.append("<tr>")
            for cell, at in cells(text, marks):
                kind = ' class="id"' if re.fullmatch(RULE_ID, cell.strip("*")) else ""  # an ID does not wrap
                out.append(f"<{name}{kind}>{inline(cell, at, tag)}</{name}>")
            out.append("</tr>")
        out.append("</table>")
        rows.clear()

    for kind, text, marks in lines:
        if kind == "row":
            rows.append((text, marks))
            continue
        table()
        if kind == "blank":
            out.append('<div class="blank"></div>')
        elif kind == "code":
            out.append(f'<div class="code">{marked_text(text, marks, tag)}</div>')
        else:
            lead = len(text) - len(text.lstrip(" "))
            text, marks = text[lead:], marks[lead:]
            if kind == "item" and text[:2] in ("- ", "* "):
                text = "• " + text[2:]
            out.append(f'<div class="{kind}{" deep" if lead >= 4 else ""}">{inline(text, marks, tag)}</div>')
    table()
    return "".join(out)


def render_rules(rows: list[dict], anchor: int | None) -> tuple[list[str], list[str]]:
    """Rows as one table, and the key points' link to each. With no `anchor`, no row is linked to."""
    out = ['<table class="rules"><thead><tr><th></th><th>Before</th><th>After</th></tr></thead><tbody>']
    links, place = [], None
    for number, row in enumerate(rows, (anchor or 0) + 1):
        if row["heading"] != place:
            place = row["heading"]
            out.append(f'<tr class="section"><th colspan="3">{esc(place)}</th></tr>')
        name = row["label"] if re.fullmatch(RULE_ID, row["label"]) else f'{place.rsplit(" › ")[-1]} ({row["label"]})'
        links.append(f'<a href="#s{number}">{esc(name)}</a> <span class="count">{row["status"]}</span>')
        mark = "" if anchor is None else f' id="s{number}"'
        out.append(f'<tr class="{row["status"]}"{mark}><th>{esc(row["label"])}<span>{row["status"]}</span></th>'
                   f'<td class="before">{render_side(row["before"], "del")}</td><td class="after">{render_side(row["after"], "ins")}</td></tr>')
    out.append("</tbody></table>")
    return out, links


SCENARIO_TITLE = re.compile(r"\*\*(.+?)\*\*\s*(?:<br\s*/?>\s*)*", re.IGNORECASE)  # a scenario's bold title, and the breaks after it


def render_cell(was: tuple | None, now: tuple | None) -> str:
    """A scenario's part: what it held, struck, above what it holds, where the two differ."""
    if was and now and was[0] != now[0]:
        return f'<div class="was">{inline(*was, "del")}</div><div>{inline(*now, "ins")}</div>'
    return inline(*(now or was), "ins") if now or was else ""


def render_scenario(header: list[str], row: dict, anchor: str = "") -> str:
    """One scenario as a block: its ID, its title and its status, then its steps on the
    left and its result on the right. The rules it shows are the reviewer's: named only
    where they changed."""
    names = [name.strip() for name in header[1:]]
    sides = []
    for side in (row["before"], row["after"]):
        if not side:
            sides.append({})
            continue
        text, marks = side[0]
        title = SCENARIO_TITLE.match(text)
        cut = title.end() if title else 0
        parts = {"title": (title[1], marks[2:2 + len(title[1])])} if title else {}
        parts["steps"] = (text[cut:], marks[cut:])
        for at, cell in enumerate(side[1:], 1):
            parts[names[at] if at < len(names) else f"column {at + 1}"] = cell
        sides.append(parts)
    was, now = sides
    results, rules = [], ""
    for name in dict.fromkeys([*now, *was]):
        if name in ("title", "steps"):
            continue
        shown = render_cell(was.get(name), now.get(name))
        if name.casefold() == "rules":
            if was and now and was.get(name, ("",))[0] != now.get(name, ("",))[0]:
                rules = f'<div class="refs">Rules: {shown}</div>'
        else:
            results.append((name, shown))
    told = "".join((f'<div class="name">{esc(name)}</div>' if len(results) > 1 else "") + f"<div>{shown}</div>" for name, shown in results)
    status = "" if row["status"] == "unchanged" else f' <span class="status">{row["status"]}</span>'
    return (f'<section class="scenario {row["status"]}"{anchor}><h3><span class="id">{esc(row["label"])}</span> '
            f'<span class="title">{render_cell(was.get("title"), now.get("title"))}</span>{status}</h3>'
            f'<div class="both"><div class="steps">{render_cell(was.get("steps"), now.get("steps"))}</div>'
            f'<div class="result">{told}</div></div>{rules}</section>')


def ticket_title(ticket: str) -> str:
    """The issue's title, or "" when GitHub does not give it: the page goes on without."""
    if not ticket.isdigit():
        return ""
    try:
        asked = subprocess.run(["gh", "issue", "view", ticket, "--json", "title", "--jq", ".title"], capture_output=True, text=True, check=False, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return asked.stdout.strip() if asked.returncode == 0 else ""


def named(changes: list[dict], tickets: list[str]) -> list[tuple[str, str]]:
    """Each folder's (name, heading): its ticket's when there is one per folder, or all of
    them for a folder alone; else the folder's own name."""
    groups = [[ticket] for ticket in tickets] if len(tickets) == len(changes) else [tickets] if tickets and len(changes) == 1 else None
    if groups is None:
        return [(change["id"], change["id"]) for change in changes]
    found = []
    for group in groups:
        names = [f"#{ticket}" if ticket.isdigit() else ticket for ticket in group]
        title = ticket_title(group[0]) if len(group) == 1 else ""
        found.append((", ".join(names), ("Ticket " if len(group) == 1 else "Tickets ") + ", ".join(names) + (f": {title}" if title else "")))
    return found


def render_diagram(file: dict) -> str:
    sides = [(name, file["diagram"][side]) for side, name in (("before", "Before"), ("after", "After"))
             if file["diagram"][side] is not None]
    return ('<table class="pair"><tr>' + "".join(f"<th>{name}</th>" for name, _ in sides) + "</tr><tr>"
            + "".join(f'<td class="diagram"><pre>{esc(text)}</pre></td>' for _, text in sides) + "</tr></table>")


def render_sections(file: dict) -> str:
    return "".join(f'<h3>{esc(section["heading"])} <span class="count">+{section["added"]} −{section["removed"]}</span></h3>'
                   '<div class="diff">' + "".join(render_line(*line) for line in section["lines"]) + "</div>" for section in file["sections"])


def gather_images(files: list[Path], tickets: list[str]) -> dict[str, list[tuple[Path, str]]]:
    """Each ticket's (image, caption): a mock's image, its ticket named by its folder or by
    the start of its name, or the page's only one. The caption is the state it shows."""
    found: dict[str, list[tuple[Path, str]]] = {}
    for file in files:
        named_as = IMAGE.fullmatch(file.name)
        if not named_as or not file.is_file():
            raise Refused(f"{file} is not a mock's image: an existing <name>-<light|dark>-<state>.png")
        folders = file.resolve().parent.parts
        ticket = next((one for one in tickets if one in folders or named_as["name"] == one), tickets[0] if len(tickets) == 1 else None)
        if ticket is None:
            raise Refused(f"{file}: no ticket of `--for` is its folder's name or the start of its own")
        found.setdefault(ticket, []).append((file, f'{named_as["state"].replace("-", " ")} ({named_as["theme"]})'))
    return found


def render_scenarios(changes: list[dict], tickets: list[str], images: dict[str, list[tuple[Path, str]]] | None = None) -> str:
    """What the owner reviews, by ticket: the screens the scenarios changed, its diagrams, then each scenario that is not as it
    was, one block each. What is not to review ends the page, folded, by ticket and file."""
    shown, folded, links, tally, anchor = [], [], [], {}, 0
    for number, (change, (name, heading)) in enumerate(zip(changes, named(changes, tickets)), 1):
        shown.append(f'<h2 id="t{number}">{esc(heading)}</h2>')
        links.append(f'<a href="#t{number}">{esc(name)}</a>')
        mine = tickets if len(changes) == 1 else tickets[number - 1:number] if len(tickets) == len(changes) else []
        for file, caption_ in (pair for ticket in mine for pair in (images or {}).get(ticket, [])):
            shown.append(f'<figure class="screen"><figcaption>{esc(caption_)}</figcaption>{image(file)}</figure>')
        drawn, blocks_, rest = [], [], []
        for file in change["files"]:
            path = f'<code>{esc(file["path"])}</code>'
            if file["diagram"]:
                drawn.append(f'<h3>{path} <span class="count">{file["status"]}</span></h3>' + render_diagram(file))
                continue
            inside = []
            if file["binary"]:
                inside.append(("a binary file", ""))
            header = file["examples"]["header"] if file["examples"] else []
            same = []
            for row in file["examples"]["rows"] if file["examples"] else []:
                if row["status"] == "unchanged":
                    same.append(row)
                    continue
                anchor += 1
                tally[row["status"]] = tally.get(row["status"], 0) + 1
                blocks_.append(render_scenario(header, row, f' id="s{anchor}"'))
            loose = [row for row in file["rules"] if row["review"] and not row["table"] and row["label"] != "heading"]
            if loose:
                inside.append((count(len(loose), "text") + " beside the scenarios", "".join(render_rules(loose, None)[0])))
            if same:
                inside.append((count(len(same), "unchanged scenario"), "".join(render_scenario(header, row) for row in same)))
            others = [row for row in file["rules"] if not row["review"]]
            if others:
                rules = sum(bool(re.fullmatch(RULE_ID, row["label"])) for row in others)
                inside.append((f'{count(rules, "rule")} changed' + (f', {count(len(others) - rules, "other change")}' if len(others) > rules else ""),
                               "".join(render_rules(others, None)[0])))
            if file["sections"]:
                inside.append((count(len(file["sections"]), "section") + " changed", render_sections(file)))
            rest += [f'<details class="fold"><summary>{path}: {line}</summary>{detail}</details>' for line, detail in inside]
        shown += drawn + blocks_
        if not drawn + blocks_:
            shown.append('<p class="none">No scenario to review.</p>')
        if rest:
            folded += [f"<h3>{esc(name)}</h3>", *rest]
    total = sum(tally.values())
    told = ", ".join(f"{tally[status]} {status}" for status in ("new", "changed", "removed") if status in tally)
    lead = (f'<p class="lead">{count(total, "scenario")} to review' + (f": {told}" if told else "") + "."
            + (" " + " · ".join(links) + "." if len(links) > 1 else "")
            + (" On the left what happens, on the right what results." if total else "") + "</p>")
    end = (['<h2 id="rest">Not to review</h2><p class="lead">The rules derive from the scenarios: they are the agents\' reference.</p>', *folded] if folded else [])
    return "\n".join([lead, *shown, *end])


def render_diff(changes: list[dict]) -> str:
    keys, detail, anchor = ['<section class="keys"><h2>Key points</h2>'], [], 0
    for change in changes:
        keys.append(f'<h3>{esc(change["id"])} <span class="count">{count(len(change["files"]), "file")} changed</span></h3>')
        if not change["files"]:
            keys.append('<p class="none">No change.</p>')
            continue
        keys.append("<ul>")
        for file in change["files"]:
            links = []
            detail.append(f'<h2><code>{esc(file["path"])}</code> <span class="count">{file["status"]}</span></h2>')
            if file["binary"]:
                detail.append('<p class="none">A binary file: not shown.</p>')
            if file["diagram"]:
                detail.append(render_diagram(file))
                links.append("a diagram")
            if file["rules"]:
                table, links = render_rules(file["rules"], anchor)
                detail += table
                anchor += len(links)
            for section in file["sections"]:
                anchor += 1
                size = f'+{section["added"]} −{section["removed"]}'
                links.append(f'<a href="#s{anchor}">{esc(section["heading"])}</a> <span class="count">{size}</span>')
                detail.append(f'<h3 id="s{anchor}">{esc(section["heading"])} <span class="count">{size}</span></h3>')
                detail.append('<div class="diff">' + "".join(render_line(*line) for line in section["lines"]) + "</div>")
            keys.append(f'<li><code>{esc(file["path"])}</code>, {file["status"]}'
                        + (": " + " · ".join(links) if links else "") + "</li>")
        keys.append("</ul>")
    return "\n".join(keys + ["</section>"] + detail)


def drawing(changes: list[dict]) -> str:
    """What draws the page's diagrams: Mermaid's bundle and the call, or a line that says
    the bundle is missing. Nothing for a page with no diagram."""
    if not any(file["diagram"] for change in changes for file in change["files"]):
        return ""
    if not MERMAID.is_file():
        return f'\n<p class="warn">{esc(MERMAID.name)} is not beside the script: each diagram shows as its text.</p>'
    bundle = re.sub("(?i)</script", r"<\\/script", MERMAID.read_text(encoding="utf-8"))
    return f"\n<script>{bundle}</script>\n<script>{DRAW}</script>"


MISSING = '<span class="none">not in the figures</span>'
NOT_WORK = "batch-audit"  # the label of the issue that holds a batch's audit
# The audit's sections the page shows as its parts 2 and 3, each by how its heading starts.
QUESTIONS, ELSEWHERE, PROPOSED = "open questions", "filed elsewhere", "proposed"
CAUSES = (("fix", "a fix"), ("rebase", "a rebase"), ("rebase_after_a_failed_check", "a rebase after a failed check"),
          ("after_a_failed_check", "a failed check"), ("unreadable", "not read"))
GRADES = (("a", "Fixed (a)"), ("b", "Folded, filed or dropped (b)"), ("c", "Rejected (c)"), ("ungraded", "Ungraded"))
LEFT = (("pull_requests", "Open pull requests", "#"), ("branches", "Remote branches", ""), ("draft_releases", "Draft releases", ""),
        ("parents_all_slices_closed", "Open issues whose slices are all closed", "#"))
LEFT_ON_THE_PROJECT = (("in_flight", "In progress or In review on the Project"), ("closed_not_done", "Closed, not Done on the Project"),
                       ("merged_not_done", "Merged pull requests, not Done on the Project"), ("unsized", "Open with no size"))


# The summary a batch's end opens with: its sections, the first three never left out.
NOTICED, TO_DECIDE, LOCAL = "what a user will notice", "possible tickets", "repository"
WRONG, OTHERS = "to look at", "other questions"
WEIGHTS = {"size:S": 1, "size:M": 2, "size:L": 4, "size:XL": 8}  # as `/flow:backlog` weighs an issue
UNSIZED = 2
SINCE_QUERY = """
query($owner: String!, $repo: String!, $since: DateTime!, $endCursor: String) {
  repository(owner: $owner, name: $repo) {
    issues(first: 100, after: $endCursor, filterBy: {since: $since}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number title createdAt closedAt
        labels(first: 20) { nodes { name } }
        subIssues { totalCount }
      }
    }
  }
}
"""


def read_summary(text: str) -> dict[str, list[str]]:
    """Each section's lines; what the page would drop or miscount is refused."""
    held: dict[str, list[str]] = {}
    for heading, lines in audit_sections(text.splitlines()):
        key = heading.lower()
        if key not in (NOTICED, TO_DECIDE, LOCAL, WRONG, OTHERS) or key in held:
            raise Refused(f'the summary: "{heading or lines[0].strip()}" is no section of it, or is there twice')
        held[key] = lines
    for key in (NOTICED, TO_DECIDE, LOCAL):
        if key not in held:
            raise Refused(f'the summary has no section "{key.capitalize()}"')
    if any(line.strip() for line in held[TO_DECIDE]) and not items(held[TO_DECIDE]):
        raise Refused('the summary: "Possible tickets" holds text and no item: one line that starts with `- ` per ticket')
    return held


def moved_since(until: datetime | None) -> dict[str, list[dict]] | None:
    """The issues opened and closed since the measure's end, as GitHub has them now, parents and
    audits apart; each with its `number`, `title` and `weight`. None: GitHub did not answer."""
    if until is None:
        return None
    try:
        asked = subprocess.run(["gh", "api", "graphql", "--paginate", "-f", f"query={SINCE_QUERY}", "-F", "owner={owner}", "-F", "repo={repo}",
                                "-f", f"since={until.isoformat()}", "--jq", ".data.repository.issues.nodes[]"],
                               capture_output=True, text=True, check=False, timeout=60)
        found = [json.loads(line) for line in asked.stdout.splitlines()] if asked.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    if found is None:
        return None
    moved: dict[str, list[dict]] = {"opened": [], "closed": []}
    for issue in found:
        labels = [label["name"] for label in issue["labels"]["nodes"]]
        if NOT_WORK in labels:
            continue
        parent = issue["subIssues"]["totalCount"] > 0
        weight = max((WEIGHTS[label] for label in labels if label in WEIGHTS), default=UNSIZED)
        for way, key in (("opened", "createdAt"), ("closed", "closedAt")):
            when = moment(issue[key]) if issue[key] else None
            if when and when > until:
                moved[way].append({"number": issue["number"], "title": issue["title"], "weight": 0 if parent else weight, "parent": parent})
    return moved


def gather_report(figures: Path, audit: Path | None, summary: Path | None = None) -> dict:
    """The audit's figures as its measure wrote them, its text by `##` section and the summary's (None: not given)."""
    def read(file: Path) -> str:
        try:
            return file.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            raise Refused(f"{file} cannot be read: {getattr(error, 'strerror', None) or error}") from error

    try:
        document = json.loads(read(figures))
    except ValueError as error:
        raise Refused(f"{figures} is not JSON: {error}") from error
    if not isinstance(document, dict) or not isinstance(document.get("current"), dict):
        raise Refused(f"{figures} holds no `current` window: it is not the document the audit's measure writes")
    return {"figures": document, "audit": None if audit is None else audit_sections(read(audit).splitlines()),
            "summary": None if summary is None else read_summary(read(summary))}


def audit_sections(lines: list[str]) -> list[tuple[str, list[str]]]:
    """The audit's text, each `##` heading with the lines under it; what precedes the first has no heading."""
    found, fenced = [("", [])], False
    for line in lines:
        if line.strip().startswith(FENCES):
            fenced = not fenced
        heading = None if fenced else re.fullmatch(r"##\s+(.*?)\s*#*", line.rstrip())
        if heading:
            found.append((heading[1], []))
        else:
            found[-1][1].append(line)
    return [(heading, held) for heading, held in found if heading or any(line.strip() for line in held)]


def at(value: object, *keys: str) -> object:
    """A value deep in the figures; MISSING where the document does not hold it."""
    for key in keys:
        if not isinstance(value, dict) or key not in value:
            return MISSING
        value = value[key]
    return value


def figure(value: object, none: str = "—") -> str:
    """A figure as the page writes it: a number, `name count` for each of a mapping's, a list's items."""
    if value is MISSING:
        return MISSING
    if value is None or value == {} or value == []:
        return none
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        return f"{value:,.1f}"
    if isinstance(value, dict):
        return ", ".join(f"{esc(str(name))} {figure(held)}" for name, held in value.items())
    if isinstance(value, list):
        return ", ".join(figure(item) for item in value)
    return esc(str(value))


def numbers(value: object, sign: str = "#") -> str:
    """A list of issue or pull request numbers, or of names."""
    if not isinstance(value, list):
        return figure(value)
    return ", ".join(f"{sign}{esc(str(item))}" for item in value) or "none"


def causes(window: object) -> object:
    """What caused the rounds beyond a branch's first, the causes that happened only."""
    sorted_rounds = at(window, "ci", "later_rounds")
    if not isinstance(sorted_rounds, dict):
        return sorted_rounds
    named = dict(CAUSES)
    return {named.get(cause, cause.replace("_", " ")): count for cause, count in sorted_rounds.items() if count} or None


def reruns(window: object) -> object:
    again = at(window, "ci", "reruns")
    if not isinstance(again, list):
        return again
    return [f"{one.get('workflow')} on {one.get('branch')}" + (f" ×{one['failed_attempts']}" if one.get("failed_attempts", 1) > 1 else "")
            for one in again if isinstance(one, dict)]


def failed_on_main(window: object) -> object:
    """The runs a push to `main` started that failed, each by its workflow and its commit."""
    failed = at(window, "ci", "failed_on_main")
    if not isinstance(failed, list):
        return failed
    return [f"{one.get('workflow')} at {str(one.get('commit') or '?')[:7]}" for one in failed if isinstance(one, dict)]


def longest_wait(window: object) -> object:
    """The pull request that waited longest for its first CI round, and how long."""
    wait = at(window, "pull_requests", "longest_wait_for_a_first_round")
    if not isinstance(wait, dict):
        return wait
    return f"{figure(wait.get('minutes'))} (#{wait.get('pull_request')})"


def start_to_end(window: object, *keys: str) -> object:
    start, end = at(window, *keys, "at_start"), at(window, *keys, "at_end")
    return MISSING if MISSING in (start, end) else f"{figure(start)} → {figure(end)}"


# Each figure of a window: its name, and how it is read from the window.
FIGURES = (
    ("Pull requests merged", lambda w: at(w, "pull_requests", "merged")),
    ("By type", lambda w: at(w, "pull_requests", "by_type")),
    ("Closed without merging", lambda w: numbers(at(w, "pull_requests", "closed_without_merging"))),
    ("Lines added", lambda w: at(w, "pull_requests", "lines_added")),
    ("Minutes from opened to merged, median", lambda w: at(w, "pull_requests", "median_minutes_to_merge")),
    ("Minutes from opened to merged, mean", lambda w: at(w, "pull_requests", "mean_minutes_to_merge")),
    ("Minutes from opened to a first CI round, longest", longest_wait),
    ("CI rounds", lambda w: at(w, "ci", "rounds")),
    ("CI rounds beyond a branch's first", lambda w: at(w, "ci", "rounds_beyond_the_first")),
    ("What caused them", causes),
    ("Failed checks, by workflow", lambda w: at(w, "ci", "failures_by_workflow")),
    ("Cancelled checks, by workflow", lambda w: at(w, "ci", "cancelled_by_workflow")),
    ("Checks run again after a failure", reruns),
    ("Runs failed on main", failed_on_main),
    ("Minutes a check takes, median by workflow", lambda w: at(w, "ci", "median_minutes_by_workflow")),
    ("Open issues, start → end", lambda w: start_to_end(w, "open", "issues")),
    ("Open Dependabot pull requests, start → end", lambda w: start_to_end(w, "open", "dependabot_pull_requests")),
)
# What the measure counts for the batch alone: the batch before has none of it.
CURRENT_ONLY = {"What caused them", "Open issues, start → end", "Open Dependabot pull requests, start → end"}


def table(head: list[str], rows: list[list[str]], numeric: int = 1) -> str:
    """A small table; its cells are HTML already. Columns from `numeric` on are numbers."""
    def row(name: str, held: list[str]) -> str:
        return "<tr>" + "".join(f'<{name}{" class=num" if index >= numeric else ""}>{cell}</{name}>'
                                for index, cell in enumerate(held)) + "</tr>"
    return '<table class="cells figures">' + row("th", head) + "".join(row("td", held) for held in rows) + "</table>"


def moment(text: object) -> datetime | None:
    try:
        found = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    return found if found.tzinfo else None


def day(text: object) -> str:
    return str(text)[:10] if moment(text) else "?"


def render_text(lines: list[str]) -> str:
    """A section of the audit, its Markdown drawn as a rule's is; a heading inside it as a small one."""
    out, run, fenced = [], [], False

    def flush() -> None:
        while run and not run[0].strip():
            run.pop(0)
        while run and not run[-1].strip():
            run.pop()
        if run:
            shown = [(kind, text, [False] * len(text)) for kind, text in for_reading(run)]
            out.append(f'<div class="rules audit">{render_side(shown, "ins")}</div>')
        run.clear()

    for line in lines:
        if line.strip().startswith(FENCES):
            fenced = not fenced
        heading = None if fenced else HEADING.fullmatch(line.strip())
        if heading:
            flush()
            out.append(f"<h4>{inline(heading[2], [False] * len(heading[2]), 'ins')}</h4>")
        else:
            run.append(line)
    flush()
    return "".join(out) or '<p class="none">Nothing.</p>'


def render_issues(issues: list, key: str, since: datetime | None, until: datetime | None) -> str:
    """The issues whose `key` moment is in the window, the batch's audit issue apart."""
    rows = []
    for issue in issues:
        when = moment(issue.get(key)) if isinstance(issue, dict) else None
        if not (when and since and until and since < when <= until) or NOT_WORK in (issue.get("labels") or []):
            continue
        how = "not planned" if key == "closedAt" and issue.get("stateReason") == "NOT_PLANNED" else ""
        rows.append([f"#{esc(str(issue.get('number')))}", esc(str(issue.get("title") or "")),
                     esc(", ".join(issue.get("labels") or [])), *([how] if key == "closedAt" else [])])
    if not rows:
        return '<p class="none">None.</p>'
    return table(["Issue", "Title", "Labels", *(["Closed as"] if key == "closedAt" else [])], rows, numeric=9)


def render_backlog(backlog: object) -> str:
    if not isinstance(backlog, dict):
        return f"<p>{MISSING}</p>"
    def sized(key: str, group: str) -> str:
        held = at(backlog, key, group)
        if not isinstance(held, list):
            return figure(held)
        return ", ".join(f"#{esc(str(one.get('number')))} {esc(str(one.get('size') or 'unsized'))}" for one in held
                         if isinstance(one, dict)) or "none"
    within = at(backlog, "within_ceiling")
    rows = [
        ["Weight, start → end", start_to_end(backlog)],
        ["Tickets, start → end", f"{figure(at(backlog, 'tickets', 'start'))} → {figure(at(backlog, 'tickets', 'end'))}"],
        ["By size at the end", figure(at(backlog, "by_size", "end"), "none")],
        ["Ceiling", figure(at(backlog, "ceiling")) + ("" if within is MISSING else " ✅ within it" if within
                                                       else ' <span class="warn">over it</span>')],
        ["Room under it", figure(at(backlog, "room"))],
        ["Healthy size the project sets", figure(at(backlog, "target"), "none set")],
        ["Added by the agent", sized("added", "coder")],
        ["Added by the owner", sized("added", "owner")],
        ["Added, waived", sized("added", "waived")],
        ["Removed: done", sized("removed", "done")],
        ["Removed: folded", sized("removed", "folded")],
        ["Removed: closed", sized("removed", "closed")],
    ]
    return table(["Backlog", "This batch"], rows, numeric=9)


def render_left(document: dict) -> str:
    """What a clean batch end leaves none of: ✅, what is left, or why it was not read."""
    def left(value: object, sign: str = "") -> str:
        if value is MISSING:
            return MISSING
        if isinstance(value, dict) and "unknown" in value:
            return f'<span class="warn">not read</span>: {esc(str(value["unknown"]))}'
        if not value:
            return "✅ none"
        return f'<span class="warn">{numbers(value, sign)}</span>'

    leftovers = at(document, "leftovers")
    rows = [[name, left(at(leftovers, key), sign)] for key, name, sign in LEFT]
    project = at(leftovers, "project")
    if isinstance(project, dict) and "unknown" not in project:
        rows += [[name, left(at(project, key), "#")] for key, name in LEFT_ON_THE_PROJECT]
        inbox = at(project, "owner_inbox_unrefined")
        rows.append(["The owner's Inbox tickets not yet refined (no defect)", figure(inbox) if inbox is MISSING else numbers(inbox)])
    else:
        rows.append(["The Project", left(project)])
    for kind, name in (("dead", "Paths a guide names that are gone"), ("ignored", "Paths a guide names that git ignores")):
        paths = at(document, "repository", "dangling_paths", kind)
        rows.append([name, left(paths) if not isinstance(paths, dict) or not paths else '<span class="warn">' + "; ".join(
            f"{esc(str(guide))}: {esc(', '.join(map(str, held)))}" for guide, held in paths.items()) + "</span>"])
    return table(["Left at the end", "Found"], rows, numeric=9)


def items(lines: list[str]) -> int:
    return sum(bool(re.match(r"(?:[-*]|\d+[.)]) ", line)) for line in lines)


def tokens_of(window: object) -> tuple[int, int] | None:
    """The tokens of a window, and those among them read again from the cache; None: not measured whole."""
    spent = at(window, "tokens")
    if not isinstance(spent, dict) or "partial_from" in spent or not isinstance(spent.get("by_kind"), list):
        return None
    kinds = [[row.get(kind) for kind in ("input", "cache_written", "cache_read", "output")] for row in spent["by_kind"]]
    if not kinds or any(not isinstance(value, int) for row in kinds for value in row):
        return None
    return sum(map(sum, kinds)), sum(row[2] for row in kinds)


def millions(value: int) -> str:
    return f"{value / 1e6:,.0f} M" if value >= 10e6 else f"{value / 1e6:,.1f} M"


def render_figures(document: dict, summary: dict[str, list[str]], moved: dict[str, list[dict]] | None) -> str:
    """The five figures of the summary; what was opened and closed since the measure is counted in."""
    current, backlog = document["current"], at(document["current"], "backlog")
    opened, closed = ([one for one in (moved or {}).get(way, []) if not one["parent"]] for way in ("opened", "closed"))

    def counted(way: str, groups: tuple[tuple[str, str], ...], after: int) -> tuple[str, str]:
        held = [(at(backlog, way, key), name) for key, name in groups]
        if not all(isinstance(found, list) for found, _ in held):
            return MISSING, ""
        said = [f"{len(found)} {name}" for found, name in held if found] + ([f"{after} since the audit"] if after else [])
        return figure(sum(len(found) for found, _ in held) + after), ", ".join(said)

    start, end, ceiling = (at(backlog, key) for key in ("at_start", "at_end", "ceiling"))
    weight = (MISSING, "")
    if isinstance(end, int):
        more = sum(one["weight"] for one in opened)
        end += more - sum(one["weight"] for one in closed)
        # What is opened once the batch has ended is the owner's or waived: it raises the ceiling as it weighs.
        asked = [one.get("size") for key in ("owner", "waived") for one in at(backlog, "added", key) or [] if isinstance(one, dict)]
        if isinstance(ceiling, int) and isinstance(start, int):
            ceiling = max(ceiling, start + sum(WEIGHTS.get(f"size:{size}", UNSIZED) for size in asked) + more)
        over = isinstance(ceiling, int) and end > ceiling
        weight = (f"{end:,} points", f"was {figure(start)}; ceiling {figure(ceiling)}" + (', <span class="warn">over it</span>' if over else ""))
    now, before = tokens_of(current), tokens_of(document.get("previous"))
    spent = ("not measured", "")
    if now:
        again = f"{now[1] / now[0]:.0%} read again from the cache" if now[0] else ""
        spent = (millions(now[0]), "; ".join(filter(None, [f"was {millions(before[0])}" if before else "", again, "CI's not in them"])))
    waiting_ = items(summary[TO_DECIDE])
    cards = (
        ("Tickets closed", *counted("removed", (("done", "done"), ("folded", "folded"), ("closed", "not planned")), len(closed))),
        ("Tickets opened", *counted("added", (("owner", "asked by the owner"), ("coder", "by the agent"), ("waived", "waived")), len(opened))),
        ("Tickets to decide", figure(waiting_), "not opened yet" if waiting_ else ""),
        ("Backlog", *weight),
        ("Tokens", *spent),
    )
    return '<div class="sum">' + "".join(f'<div{" class=ask" if name == "Tickets to decide" and waiting_ else ""}>{name}<b>{value}</b><span>{detail}</span></div>'
                                         for name, value, detail in cards) + "</div>"


def render_summary(document: dict, summary: dict[str, list[str]], moved: dict[str, list[dict]] | None) -> str:
    """What the owner reads of a batch's end; its whole report is folded after it."""
    out = ["<h2>What a user will notice</h2>", render_text(summary[NOTICED]), "<h2>In figures</h2>", render_figures(document, summary, moved)]
    red = failed_on_main(document["current"])
    wrong = render_text(summary[WRONG]) if any(line.strip() for line in summary.get(WRONG, [])) else ""
    if not wrong and isinstance(red, list) and red:
        wrong = f"<p>Runs failed on <code>main</code>: {figure(red)}.</p>"
    if wrong:
        out.append("<h2>To look at</h2>" + wrong)
    out.append("<h2>To decide</h2>")
    if items(summary[TO_DECIDE]):
        out.append("<p>Possible tickets, each opened on the owner's yes alone:</p>" + render_text(summary[TO_DECIDE]))
    else:
        out.append('<p class="none">No ticket.</p>')
    if any(line.strip() for line in summary.get(OTHERS, [])):
        out.append("<h3>Other questions</h3>" + render_text(summary[OTHERS]))
    lines = [f"<li>{way} #{one['number']}: {esc(one['title'])}</li>" for way in ("opened", "closed") for one in (moved or {}).get(way, [])]
    if moved is None:
        out.append('<p class="warn">GitHub did not say what was opened and closed since the audit: the figures stop at it.</p>')
    elif lines:
        out.append("<h3>Since the audit</h3><ul>" + "".join(lines) + "</ul>")
    gone = {one["number"] for one in (moved or {}).get("closed", [])}
    return "".join(out) + "<h2>Repository</h2>" + render_repository(document, summary, gone)


def render_repository(document: dict, summary: dict[str, list[str]], closed: set[int]) -> str:
    """What the audit's measure found left on GitHub and on the Project, but the issues closed since, and what the cleaning left here; one line when it is nothing."""
    places = [(at(document, "leftovers"), LEFT), (at(document, "leftovers", "project"), LEFT_ON_THE_PROJECT)]
    found = []
    for place, kinds in places:
        for key, name, *sign in kinds:
            value = at(place, key)
            if isinstance(value, list):
                value = [one for one in value if one not in closed]
            if value is MISSING or isinstance(value, dict):
                found.append(f"<li>{name}: not read</li>")
            elif value:
                found.append(f"<li>{name}: {numbers(value, *(sign or ['#']))}</li>")
    here = render_text(summary[LOCAL]) if any(line.strip() for line in summary[LOCAL]) else ""
    return here + (f"<ul>{''.join(found)}</ul>" if found else "") or "<p>✅ Clean: nothing is left.</p>"


def render_report(found: dict) -> tuple[str, str]:
    """The page's kind for its title, and its body: the report, the open questions, the tickets."""
    document, audit = found["figures"], found["audit"]
    current, previous = document["current"], document.get("previous")
    since, until = moment(current.get("since")), moment(current.get("until"))
    kind = f"Batch {day(current.get('since'))} to {day(current.get('until'))}"
    out = [f'<p class="count">Every figure is read from the audit\'s measure; '
           f'{"the batch before runs from " + day(previous.get("since")) + " to " + day(previous.get("until")) if isinstance(previous, dict) else "there is no batch before to compare"}.</p>']
    cut_short = document.get("truncated")
    if cut_short:
        out.append(f'<p class="warn">The list of {esc(" and ".join(map(str, cut_short)))} does not reach back to the earliest batch end: the oldest figures are incomplete.</p>')

    out.append("<h2>1. Report</h2><h3>Figures</h3>")
    rows = []
    for name, read in FIGURES:
        before = "—" if not isinstance(previous, dict) or name in CURRENT_ONLY else figure(read(previous))
        rows.append([name, figure(read(current)), before])
    out.append(table(["Figure", "This batch", "The batch before"], rows))
    out.append("<h3>Backlog</h3>" + render_backlog(at(current, "backlog")))

    issues = at(document, "records", "issues")
    pulls = at(document, "records", "pull_requests")
    out.append("<h3>Issues created</h3>" + (render_issues(issues, "createdAt", since, until) if isinstance(issues, list) else f"<p>{MISSING}</p>"))
    out.append("<h3>Issues closed</h3>" + (render_issues(issues, "closedAt", since, until) if isinstance(issues, list) else f"<p>{MISSING}</p>"))
    out.append("<h3>Pull requests merged</h3>")
    if not isinstance(pulls, list):
        out.append(f"<p>{MISSING}</p>")
    elif not pulls:
        out.append('<p class="none">None.</p>')
    else:
        out.append(table(["Pull request", "Title", "Merged"], [
            [f"#{esc(str(pr.get('number')))}", esc(str(pr.get("title") or "")), esc(str(pr.get("mergedAt") or "")[:16].replace("T", " "))]
            for pr in pulls if isinstance(pr, dict)], numeric=9))

    out.append("<h3>Reviewers in CI</h3>")
    lanes = at(document, "lanes", "by_lane")
    if not isinstance(lanes, dict):
        out.append(f"<p>{MISSING}</p>")
    elif not lanes:
        out.append('<p class="none">No lane reported on a pull request of the batch.</p>')
    else:
        out.append(table(["Lane", "Reports", "🔴 and 🟡 findings", *(name for _, name in GRADES)], [
            [esc(str(lane)), figure(at(held, "reports")), figure(at(held, "findings")), *(figure(at(held, grade)) for grade, _ in GRADES)]
            for lane, held in lanes.items()]))
    cut = at(document, "lanes", "cut")
    if isinstance(cut, list) and cut:
        out.append(f'<p class="warn">GitHub gave the comments of {numbers(cut)} in part: the figures above may be short.</p>')

    out.append("<h3>Tools the usage log saw</h3>")
    usage = at(document, "repository", "usage")
    if not isinstance(usage, dict):
        out.append(f"<p>{MISSING}</p>")
    else:
        counts = [usage.get(key) if isinstance(usage.get(key), dict) else {} for key in ("runs", "failed", "no_outcome")]
        tools = sorted(set().union(*counts))
        if tools:
            out.append(table(["Tool", "Runs", "Failed", "No outcome"], [[esc(str(tool)), *(figure(held.get(tool, 0)) for held in counts)] for tool in tools]))
        first = usage.get("first_line")
        out.append(f'<p class="count">{"The log starts at " + esc(str(first)) if first else "The log holds no line in the batch"}: '
                   "it is local and CI writes none, so a tool it never saw is no finding.</p>")
        never = usage.get("never_run")
        if never:
            out.append(f"<p>Never seen: {numbers(never, '')}.</p>")

    guides = at(document, "repository", "guides")
    if isinstance(guides, dict) and guides:
        out.append("<h3>Guides, in lines</h3>" + table(["Guide", "Now", "At the batch before"], [
            [esc(str(guide)), figure(at(held, "lines"), "gone"), figure(at(held, "was"), "new")] for guide, held in guides.items()]))
    out.append("<h3>Left at the end</h3>" + render_left(document))

    def part(start: str) -> str:
        if audit is None:
            return '<p class="none">The audit\'s text was not given (<code>--audit</code>).</p>'
        held = [lines for heading, lines in audit if heading.lower().startswith(start)]
        return render_text(held[0]) if held else f'<p class="none">The audit has no section "{esc(start.capitalize())}".</p>'

    out.append("<h2>2. Open questions</h2>" + part(QUESTIONS))
    out.append("<h2>3. Tickets</h2><h3>Filed on another repository</h3>" + part(ELSEWHERE))
    out.append("<h3>Proposed for the next batch: one task at most, created on the owner's yes</h3>" + part(PROPOSED))
    others = [(heading, lines) for heading, lines in audit or [] if not heading.lower().startswith((QUESTIONS, ELSEWHERE, PROPOSED))]
    if others:
        out.append(f'<details class="fold"><summary>The audit\'s other sections ({len(others)})</summary>'
                   + "".join((f"<h3>{esc(heading)}</h3>" if heading else "") + render_text(lines) for heading, lines in others) + "</details>")
    return kind, "".join(out)


def render_design(file: Path) -> tuple[str, str]:
    """The page's kind and its body; `app`'s size scripts are read for this page only."""
    import design_view

    try:
        tickets = design_view.gather(file)
    except design_view.Stop as stop:
        raise Refused(str(stop)) from stop
    return "Design " + ", ".join(str(found["id"]) for found in tickets), design_view.render(tickets, esc)


def project() -> str:
    """The repository the script is run from: its origin's name, else its folder's; none outside a checkout."""
    top = git(Path.cwd(), "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        return ""
    origin = os.fsdecode(git(Path.cwd(), "config", "remote.origin.url").stdout).strip().rstrip("/")
    name = re.split(r"[/:]", origin)[-1].removesuffix(".git")
    return name or Path(os.fsdecode(top.stdout).rstrip("\n")).name


def version(page: Path, subject: str, mark: str) -> int:
    """One more than the last page of that subject in the page's folder, or that page's
    own when it shows the same; 1 for a subject's first page."""
    last = (0, "")
    for other in page.parent.glob("*.html"):
        try:
            with other.open(encoding="utf-8", errors="replace") as file:
                said = META.search(file.read(2048))
        except OSError:
            continue
        if said and html.unescape(said[1]) == subject:
            last = max(last, (int(said[2]), said[3]))
    return last[0] if last[0] and last[1] == mark else last[0] + 1


def write_page(page: Path, kind: str, body: str) -> None:
    """The page, titled by its project, its version from the second on, then its kind."""
    name = project()
    subject = " · ".join(filter(None, (name, kind)))
    mark = hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]
    number = version(page, subject, mark)
    title = " · ".join(filter(None, (name, f"v{number}" if number > 1 else "", kind)))
    text = PAGE.read_text(encoding="utf-8")
    for key, value in (("title", esc(title)), ("subject", esc(subject)), ("version", str(number)), ("mark", mark),
                       ("when", time.strftime("%Y-%m-%d %H:%M")), ("body", body)):
        text = text.replace("{{" + key + "}}", value)
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(text, encoding="utf-8")


def open_page(page: Path) -> str:
    """Asks the default browser, and says what was done."""
    if sys.platform not in ("darwin", "win32") and not any(
            os.environ.get(key) for key in ("DISPLAY", "WAYLAND_DISPLAY", "BROWSER")):
        return "not opened: there is no display; the page is to be opened by hand"
    try:
        asked = webbrowser.open(page.as_uri())
    except webbrowser.Error:
        asked = False
    if asked:
        return ASKED
    return "not opened: no browser was found; the page is to be opened by hand"


def pages_folder() -> Path | None:
    """`proposal-view.folder` of the project the script is run from, if it sets one."""
    top = git(Path.cwd(), "rev-parse", "--show-toplevel")
    file = Path(os.fsdecode(top.stdout).rstrip("\n")) / ".claude" / "daneel.json"
    if top.returncode != 0 or not file.is_file():
        return None
    try:
        settings = json.loads(file.read_text(encoding="utf-8"))
    except ValueError as error:
        raise Refused(f".claude/daneel.json is not JSON: {error}") from error
    section = settings.get("proposal-view", {}) if isinstance(settings, dict) else {}
    if not isinstance(section, dict):
        raise Refused("`proposal-view` in .claude/daneel.json is not an object")
    unknown = sorted(set(section) - SETTINGS)
    if unknown:
        raise Refused(f"unknown proposal-view settings in .claude/daneel.json: {', '.join(unknown)} (known: {', '.join(sorted(SETTINGS))})")
    folder = section.get("folder")
    if folder is None:
        return None
    if not isinstance(folder, str) or not Path(folder).expanduser().is_absolute():
        raise Refused("`proposal-view.folder` in .claude/daneel.json is a folder from `~` or `/`")
    return Path(folder).expanduser()


def outside_the_project(page: Path) -> None:
    """The page holds a spec's words or megabytes of images: it never lands in the checkout
    the script is run from."""
    top = git(Path.cwd(), "rev-parse", "--show-toplevel")
    if top.returncode == 0 and page.is_relative_to(Path(os.fsdecode(top.stdout).rstrip("\n")).resolve()):
        raise Refused(f"{page} is inside the project's checkout: give a file of the scratchpad, or a `proposal-view.folder` outside it")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="proposal-view.py", description="One page the owner reads before a gate asks for the yes.")
    kinds = parser.add_subparsers(dest="kind", required=True)
    mocks = kinds.add_parser("mocks", help="the mocks of design proposals")
    mocks.add_argument("--out", required=True, type=Path, metavar="<page>")
    mocks.add_argument("folders", nargs="+", type=Path, metavar="<folder>")
    diff = kinds.add_parser("diff", help="the change each folder under git holds")
    diff.add_argument("--out", required=True, type=Path, metavar="<page>")
    diff.add_argument("--first", metavar="<heading>", help="the section that holds the scenarios the owner reviews; the rest is folded")
    diff.add_argument("--for", dest="tickets", metavar="<tickets>", help="the tickets the change is for, comma-separated, for the page's title")
    diff.add_argument("--images", action="append", default=[], type=Path, metavar="<image>",
                      help="a mock's image shown above its ticket's scenarios; once per image")
    diff.add_argument("folders", nargs="+", type=Path, metavar="<folder>")
    rules = kinds.add_parser("rules", help="the change of the project's rules documents and ADRs, and what of it waits for the owner's yes")
    rules.add_argument("--out", type=Path, metavar="<page>")
    rules.add_argument("--since", metavar="<ref>", help="the change against the commit the branch left <ref> at; default HEAD, what is not committed")
    rules.add_argument("--for", dest="tickets", metavar="<tickets>", help="the tickets the change is for, comma-separated, for the page's title")
    rules.add_argument("--keys", action="store_true", help="print each waiting one's key and nothing else; no page")
    design = kinds.add_parser("design", help="where the code of a batch's tickets goes: the folders today, then after")
    design.add_argument("--out", required=True, type=Path, metavar="<page>")
    design.add_argument("design", type=Path, metavar="<design>", help="the JSON document of the tickets and their trees")
    report = kinds.add_parser("report", help="a batch's end: its figures, then the audit's open questions and tickets")
    report.add_argument("--out", required=True, type=Path, metavar="<page>")
    report.add_argument("--audit", type=Path, metavar="<text>", help="the audit's Markdown, for its open questions and its tickets")
    report.add_argument("--summary", type=Path, metavar="<text>", help="the Markdown the page opens with, the report folded after it")
    report.add_argument("--rules", action="store_true", help="the page ends with every rule and ADR changed since the batch before ended")
    report.add_argument("figures", type=Path, metavar="<figures>", help="the JSON document the audit's measure writes")
    args = parser.parse_args(argv)
    said = []
    try:
        if args.kind == "rules":
            changes, waits = gather_rules(args.since, tracked=args.keys)
            if args.keys:
                print("\n".join(dict.fromkeys(key for _, key, _, _ in waits)), end="\n" if waits else "")
                return 0
            said = waiting(waits)
            if not args.out:
                print("\n".join(said))
                return 0
        page = asked = args.out.resolve()
        folder = pages_folder()
        if folder:
            page = (folder / page.name).resolve()
        for file in {page, asked}:
            outside_the_project(file)
        if args.kind == "mocks":
            proposals = gather_mocks(args.folders)
            title, body = "Mocks " + ", ".join(entry["id"] for entry in proposals), render_mocks(proposals)
        elif args.kind == "design":
            title, body = render_design(args.design)
        elif args.kind == "report":
            found = gather_report(args.figures, args.audit, args.summary)
            title, body = render_report(found)
            heading, changed = "Rules and ADRs changed in the batch", render_batch_rules(found["figures"]["current"].get("since")) if args.rules else ""
            if found["summary"] is not None:
                folded = ([(heading, changed)] if changed else []) + [("Full report", body)]
                body = render_summary(found["figures"], found["summary"], moved_since(moment(found["figures"]["current"].get("until")))) + "".join(
                    f'<details class="full"><summary>{name}</summary>{held}</details>' for name, held in folded)
            elif changed:
                body += f"<h2>4. {heading}</h2>{changed}"
        elif args.kind == "rules":
            if not changes[0]["files"]:
                raise Refused("no rules document and no ADR changed: there is nothing to show")
            tickets = [one.strip() for one in (args.tickets or "").split(",") if one.strip()]
            title = "Rules" + (" " + ", ".join(tickets) if tickets else "")
            body = (f'<section class="keys"><h2>{esc(said[0].rstrip(":"))}</h2><ul>' + "".join(f"<li>{esc(line.strip())}</li>" for line in said[1:])
                    + "</ul></section>" + render_diff(changes) + drawing(changes))
        else:
            changes = gather_diff(args.folders, args.first)
            if not any(change["files"] for change in changes):
                raise Refused("no folder holds a change: there is nothing to show")
            tickets = [one.strip() for one in (args.tickets or "").split(",") if one.strip()]
            if args.images and not (args.first and tickets and (len(changes) == 1 or len(tickets) == len(changes))):
                raise Refused("`--images` goes with `--first` and `--for`, one ticket per folder")
            images = gather_images(args.images, tickets)
            title = "Spec " + ", ".join(tickets or [change["id"] for change in changes])
            body = (render_scenarios(changes, tickets, images) if args.first else render_diff(changes)) + drawing(changes)
        write_page(page, title, body)
        if asked != page:
            asked.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(page, asked)
    except Refused as refused:
        print(f"proposal-view: {refused}", file=sys.stderr)
        return 1
    print(page)
    print(open_page(page))
    print(SHARE.format(page=asked))
    if said:
        print("\n".join(said))
    return 0


if __name__ == "__main__":
    sys.exit(main())
