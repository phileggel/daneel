#!/usr/bin/env python3
"""proposal-view.py — one page the owner reads before a gate asks for the yes.

  proposal-view.py mocks --out <page> <folder>...
      the mocks of design proposals. Each <folder> is what `/app:design-proposal` leaves:
      `<name>-<light|dark>-<state>.png`, a state's current image as `<state>-current`,
      and the note `<id>.md`. A folder is one proposal; a folder holding several notes,
      none named as the folder, is one proposal per name.
  proposal-view.py diff --out <page> <folder>...
      the change each <folder> under git holds against its HEAD, new files included: by
      file and by section heading, the changed words marked. A folder inside a checkout
      shows that folder's change only.

The page is one HTML file with everything in it (images as `data:` URIs, styles inline):
it reads no file beside it and fetches nothing. The key points come first: each note, a
missing image, what changed and where. The script reads the folders and git itself, so
nothing the owner validates is retyped on the way.

It prints the page's path, then whether the default browser was asked to open it. It
asks no browser when there is no display (Linux with no DISPLAY, WAYLAND_DISPLAY or
BROWSER), and says so.

Exit codes: 0 the page is written; 1 refused or nothing to show, the reason printed;
2 usage error.
"""

import argparse
import base64
import difflib
import html
import os
import re
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

PAGE = Path(__file__).with_name("page.html")
IMAGE = re.compile(r"(?P<name>.+?)-(?P<theme>light|dark)-(?P<state>.+)\.png")
THEMES = ("light", "dark")
HEADING = re.compile(r"(#{1,6})\s+(.*)")
TOKEN = re.compile(r"\s+|\w+|[^\w\s]")
LABEL = re.compile(r"(?:[-*] )?(?P<label>[^\s:][^:]{0,23}:)\s+(?P<text>\S.*)")  # `Adds: a column`
NO_HEADING = "(before the first heading)"
CONTEXT = 3
ALIKE = 0.5  # two lines sharing at least this part of their words have the changed ones marked


class Refused(Exception):
    """The page is not written; the message says why."""


# ── What is shown: gathered here, displayed further down ────────────────────────────────


def gather_mocks(folders: list[Path]) -> list[dict]:
    """One entry per proposal: its id, its note, its views with each state's images."""
    proposals = []
    for folder in folders:
        if not folder.is_dir():
            raise Refused(f"{folder} is not a folder")
        notes = {note.stem: note.read_text(encoding="utf-8").strip() for note in sorted(folder.glob("*.md"))}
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
            groups = [(one, notes.get(one, ""), {one: states}) for one, states in names.items()]
        else:
            ident = name if name in notes or not notes else next(iter(notes))
            groups = [(ident, notes.get(ident, ""), names)]
        proposals += [proposal(ident, note, views) for ident, note, views in groups]
    return proposals


def proposal(ident: str, note: str, names: dict) -> dict:
    views, warnings = [], []
    for name, found in names.items():
        states = []
        for state, themes in found.items():
            changed = any("current" in sides for sides in themes.values())
            for theme in THEMES:
                sides = themes.get(theme, {})
                if "proposed" not in sides:
                    warnings.append(f"{name}, {state}: no {theme} mock")
                if changed and "current" not in sides:
                    warnings.append(f"{name}, {state}: no {theme} image of the current state")
            states.append({
                "state": state,
                "kind": "changed" if changed else "new",
                "themes": [{"theme": theme, **{side: themes.get(theme, {}).get(side) for side in ("current", "proposed")}}
                           for theme in THEMES],
            })
        views.append({"name": name, "states": states})
    return {"id": ident, "note": note, "views": views, "warnings": warnings}


def git(checkout: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(checkout), *args], capture_output=True)


def gather_diff(folders: list[Path]) -> list[dict]:
    """One entry per folder: its changed files, each cut into the sections that change."""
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
            files.append(changed_file(now, old, new))
        changes.append({"id": folder.resolve().name, "files": sorted(files, key=lambda file: file["path"])})
    return changes


def changed_file(path: str, old: bytes | None, new: bytes | None) -> dict:
    status = "added" if old is None else "removed" if new is None else "changed"
    if b"\0" in (old or b"") + (new or b""):
        return {"path": path, "status": status, "sections": [], "binary": True}
    before = (old or b"").decode("utf-8", errors="replace").splitlines()
    after = (new or b"").decode("utf-8", errors="replace").splitlines()
    return {"path": path, "status": status, "sections": sections(before, after), "binary": False}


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


# ── How it is displayed: one HTML page ──────────────────────────────────────────────────


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def image(file: Path | None) -> str:
    if file is None:
        return '<span class="warn">missing</span>'
    data = base64.b64encode(file.read_bytes()).decode("ascii")
    return f'<img alt="{esc(file.name)}" src="data:image/png;base64,{data}">'


def note_of(entry: dict) -> str:
    """The note, its labels (`Adds:`, `Open point:`) in one column and their text in the next."""
    if not entry["note"]:
        return '<p class="none">No note.</p>'
    rows = []
    for line in filter(None, map(str.strip, entry["note"].splitlines())):
        match = LABEL.fullmatch(line)
        rows.append(f'<span class="label">{esc(match["label"])}</span><span>{esc(match["text"])}</span>' if match
                    else f'<span class="whole">{esc(line)}</span>')
    return f'<div class="note">{"".join(rows)}</div>'


def count(number: int, word: str) -> str:
    return f"{number} {word}{'' if number == 1 else 's'}"


def render_mocks(proposals: list[dict]) -> str:
    keys, detail = ['<section class="keys"><h2>Key points</h2>'], []
    for index, entry in enumerate(proposals, 1):
        states = [state for view in entry["views"] for state in view["states"]]
        changed = sum(state["kind"] == "changed" for state in states)
        keys.append(f'<h3><a href="#p{index}">{esc(entry["id"])}</a> <span class="count">'
                    f'{count(len(states), "state")}: {changed} changed, {len(states) - changed} new</span></h3>')
        keys.append(note_of(entry))
        if entry["warnings"]:
            keys.append('<ul class="warn">' + "".join(f"<li>{esc(warning)}</li>" for warning in entry["warnings"]) + "</ul>")
        detail.append(f'<h2 id="p{index}">{esc(entry["id"])}</h2>')
        if len(proposals) > 1:
            detail.append(note_of(entry))
        for view in entry["views"]:
            if len(entry["views"]) > 1 or view["name"] != entry["id"]:
                detail.append(f'<h3>{esc(view["name"])}</h3>')
            for state in view["states"]:
                sides = ("current", "proposed") if state["kind"] == "changed" else ("proposed",)
                detail.append(f'<h4>{esc(state["state"])} — {state["kind"]}</h4>')
                detail.append('<table class="pair"><tr><th class="theme"></th>'
                              + "".join(f"<th>{side.capitalize()}</th>" for side in sides) + "</tr>")
                for theme in state["themes"]:
                    detail.append(f'<tr><th class="theme">{theme["theme"]}</th>'
                                  + "".join(f"<td>{image(theme[side])}</td>" for side in sides) + "</tr>")
                detail.append("</table>")
    return "\n".join(keys + ["</section>"] + detail)


def render_line(kind: str, pieces: list) -> str:
    if kind == "gap":
        return '<div class="gap">⋯</div>'
    tag = {"add": "ins", "del": "del"}.get(kind)
    text = "".join(f"<{tag}>{esc(piece)}</{tag}>" if changed and tag else esc(piece) for piece, changed in pieces)
    sign = {"add": "+", "del": "-", "same": " "}[kind]
    return f'<div class="{kind}">{sign} {text}</div>'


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


def write_page(page: Path, title: str, body: str) -> None:
    text = PAGE.read_text(encoding="utf-8")
    for key, value in (("title", esc(title)), ("when", time.strftime("%Y-%m-%d %H:%M")), ("body", body)):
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
        return "the default browser was asked to open it"
    return "not opened: no browser was found; the page is to be opened by hand"


def outside_the_project(page: Path) -> None:
    """The page holds a spec's words or megabytes of images: it never lands in the checkout
    the script is run from."""
    top = git(Path.cwd(), "rev-parse", "--show-toplevel")
    if top.returncode == 0 and page.is_relative_to(Path(os.fsdecode(top.stdout).rstrip("\n")).resolve()):
        raise Refused(f"{page} is inside the project's checkout: give a file of the scratchpad")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="proposal-view.py", description="One page the owner reads before a gate asks for the yes.")
    kinds = parser.add_subparsers(dest="kind", required=True)
    mocks = kinds.add_parser("mocks", help="the mocks of design proposals")
    mocks.add_argument("--out", required=True, type=Path, metavar="<page>")
    mocks.add_argument("folders", nargs="+", type=Path, metavar="<folder>")
    diff = kinds.add_parser("diff", help="the change each folder under git holds")
    diff.add_argument("--out", required=True, type=Path, metavar="<page>")
    diff.add_argument("folders", nargs="+", type=Path, metavar="<folder>")
    args = parser.parse_args(argv)
    page = args.out.resolve()
    try:
        outside_the_project(page)
        if args.kind == "mocks":
            proposals = gather_mocks(args.folders)
            title, body = "Mocks — " + ", ".join(entry["id"] for entry in proposals), render_mocks(proposals)
        else:
            changes = gather_diff(args.folders)
            if not any(change["files"] for change in changes):
                raise Refused("no folder holds a change: there is nothing to show")
            title, body = "Spec change — " + ", ".join(change["id"] for change in changes), render_diff(changes)
        write_page(page, title, body)
    except Refused as refused:
        print(f"proposal-view: {refused}", file=sys.stderr)
        return 1
    print(page)
    print(open_page(page))
    return 0


if __name__ == "__main__":
    sys.exit(main())
