"""design_view.py — the `design` page of `proposal-view.py`: per ticket one sentence, then
plain folder trees one under the other, today's and what follows. A module, not a command.

<design> is a JSON document, paths from the checkout's root:

  {"tickets": [{"id": 123, "says": "one sentence", "folders": ["src/orders"],
    "trees": [{"name": "After",
               "changed": {"src/orders/list.tsx": [180, "the filter leaves"]},
               "added": {"src/orders/filter.tsx": [90, "the filter"]}}]}]}

`folders` are shown whole. `trees` holds one tree, or one per answer where there is a
choice, each with its own name; `name` may be left out where there is one. A path gives its
number of lines after the change, an estimate, and a few words; a changed file of 0 lines
goes. The rest is read from the checkout the script is run from: the Rust and TypeScript
files git tracks or would track, their lines and their ceilings, as `outline.py` reads
them, test files left out. A folder in which no tree changes anything is closed: its files and
lines on one line.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_base import SIZE_SETTINGS, Stop, lines, local_settings, project_root, size_settings, tracked  # noqa: E402
from outline import SOURCES, ceiling_of, is_test  # noqa: E402

TICKET, TREE = {"id", "says", "folders", "trees"}, {"name", "changed", "added"}


def is_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def keys(given: object, known: set[str], where: str) -> dict:
    if not isinstance(given, dict):
        raise Stop(f"{where} is not an object")
    if set(given) - known:
        raise Stop(f"{where}: unknown {', '.join(sorted(set(given) - known))} (known: {', '.join(sorted(known))})")
    return given


def estimates(tree: dict, key: str, least: int, where: str) -> dict[str, tuple[int, str]]:
    given = tree.get(key, {})
    if not isinstance(given, dict):
        raise Stop(f"{where}: `{key}` is not an object of path to [lines, words]")
    for path, value in given.items():
        if not (isinstance(value, list) and len(value) == 2 and type(value[0]) is int and value[0] >= least and is_text(value[1])):
            raise Stop(f"{where}: {path} is not given as [lines, words], lines being {least} or more")
    return {path: (value[0], value[1].strip()) for path, value in given.items()}


def under(path: str, folder: str) -> bool:
    return path.startswith(folder + "/")


def gather(file: Path) -> list[dict]:
    """Each ticket with its files as they are and its trees, every path checked."""
    try:
        document = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise Stop(f"{file} is not a JSON document that can be read: {error}") from error
    tickets = keys(document, {"tickets"}, str(file)).get("tickets")
    if not isinstance(tickets, list) or not tickets:
        raise Stop(f"{file} holds no ticket")
    root = project_root()
    settings = size_settings(local_settings(root, "size-check", SIZE_SETTINGS))
    return [ticket(root, settings, given) for given in tickets]


def ticket(root: Path, settings: dict, given: object) -> dict:
    ident = given.get("id") if isinstance(given, dict) else None
    if type(ident) is not int:
        raise Stop("a ticket has no `id`, its issue's number")
    where = f"#{ident}"
    keys(given, TICKET, where)
    if not is_text(given.get("says")):
        raise Stop(f"{where} has no sentence (`says`)")
    folders = given.get("folders")
    if not isinstance(folders, list) or not folders or not all(is_text(folder) for folder in folders):
        raise Stop(f"{where} names no folder to show (`folders`)")
    folders = [folder.rstrip("/") for folder in folders]
    for at, folder in enumerate(folders):
        if folder.startswith(("/", ".")) or ".." in folder.split("/") or not (root / folder).is_dir():
            raise Stop(f"{where}: {folder} is no folder of the checkout, given from its root")
        if any(folder == other or under(folder, other) or under(other, folder) for other in folders[:at]):
            raise Stop(f"{where}: {folder} is shown twice, by itself or inside another folder")
    trees = given.get("trees")
    if not isinstance(trees, list) or not trees:
        raise Stop(f"{where} holds no tree of what follows (`trees`)")
    present = {path for path in tracked(root, *folders) if not is_test(path)}
    after = []
    for tree in trees:
        keys(tree, TREE, f"{where}, a tree")
        name = tree.get("name", "After" if len(trees) == 1 else None)
        if not is_text(name) or name in (other["name"] for other in after):
            raise Stop(f"{where}: each tree of a choice has a name of its own")
        said = f"{where}, {name}"
        changed, added = estimates(tree, "changed", 0, said), estimates(tree, "added", 1, said)
        if not changed and not added:
            raise Stop(f"{said}: nothing is changed or added")
        for path in changed:
            if path not in present:
                raise Stop(f"{said}: {path} is changed, and is no production file of the folders shown")
        for path in added:
            parts = path.split("/")
            if "" in parts or "." in parts or ".." in parts or not any(under(path, folder) for folder in folders):
                raise Stop(f"{said}: {path} is added outside the folders shown")
            if is_test(path):
                raise Stop(f"{said}: {path} is a test file, which the page leaves out")
            if (root / path).exists():
                raise Stop(f"{said}: {path} is added, and exists")
        after.append({"name": name.strip(), "changed": changed, "added": added})
    named = {path for tree in after for path in (*tree["changed"], *tree["added"])}
    sizes = {path: lines((root / path).read_bytes()) for path in sorted(present) if path.endswith(SOURCES) or path in named}
    ceilings = {path: ceiling_of(path, settings) for path in {*sizes, *named}}
    opened = {"/".join(parts[:end]) for parts in (path.split("/") for path in named) for end in range(1, len(parts))}
    return {"id": ident, "says": given["says"].strip(), "folders": folders, "opened": opened, "sizes": sizes, "ceilings": ceilings,
            "existing": {folder for path in sizes for folder in parents(path)} | set(folders), "trees": after}


def parents(path: str) -> list[str]:
    parts = path.split("/")
    return ["/".join(parts[:end]) for end in range(1, len(parts))]


def listing(found: dict, folder: str, tree: dict | None) -> list[tuple[str, str, bool]]:
    """(the name behind its branches, what is said of it, whether the tree changes it), a
    line each. `tree` None: as it is today."""
    changed, added = (tree["changed"], tree["added"]) if tree else ({}, {})
    paths = sorted({*found["sizes"], *added})

    def file(path: str) -> tuple[str, bool]:
        size, words = changed.get(path) or added.get(path) or (found["sizes"].get(path), "")
        ceiling = found["ceilings"][path]
        frozen = "frozen" if ceiling is not None and size > ceiling else ""
        count = f"new, ~{size}" if path in added else str(size) if path not in changed else f"{found['sizes'][path]} → " + (f"~{size}" if size else "gone")
        return "  ".join(filter(None, (count, frozen, words))), path in changed or path in added

    def inside(folder: str, stem: str) -> list[tuple[str, str, bool]]:
        here = [path for path in paths if under(path, folder)]
        names = {path[len(folder) + 1:].split("/")[0]: "/" in path[len(folder) + 1:] for path in here}
        out = []
        ordered = sorted(names, key=lambda name: (not names[name], name))
        for name in ordered:
            last, path = name == ordered[-1], f"{folder}/{name}"
            shown = f"{stem}{'└── ' if last else '├── '}{name}"
            if not names[name]:
                out.append((shown, *file(path)))
            elif path in found["opened"]:
                new = path not in found["existing"]
                out += [(shown + "/", "new" if new else "", new), *inside(path, stem + ("    " if last else "│   "))]
            else:
                held = [found["sizes"][one] for one in here if under(one, path)]
                out.append((shown + "/", f"{len(held)} file{'' if len(held) == 1 else 's'}, {sum(held)} lines", False))
        return out

    return [(folder + "/", "", False), *inside(folder, "")]


def render(tickets: list[dict], esc) -> str:
    out = []
    for found in tickets:
        out.append(f'<h2 id="t{found["id"]}">#{found["id"]}</h2><p>{esc(found["says"])}</p>')
        trees = [("Today", None), *((tree["name"], tree) for tree in found["trees"])]
        shown = [(name, [listing(found, folder, tree) for folder in found["folders"]]) for name, tree in trees]
        wide = max(len(line) for _, folders in shown for rows in folders for line, said, _ in rows if said)
        for name, folders in shown:
            text = "\n\n".join("\n".join(
                f"<b>{esc(line.ljust(wide))}  {esc(said)}</b>" if bold else esc(f"{line.ljust(wide)}  {said}".rstrip())
                for line, said, bold in rows) for rows in folders)
            out.append(f'<h3>{esc(name)}</h3><pre class="tree">{text}</pre>')
    return "\n".join(out)
