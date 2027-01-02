#!/usr/bin/env python3
"""guides-check.py — what a guide names that does not exist, so no agent looks for it by reading.

  guides-check.py [--base <ref>] <guide>...
      one line per name a guide holds and the project does not, its line first:
        a path in backticks whose first folder is one of the project's (`docs/orders.md`)
        the target of a Markdown link to a file
        a recipe the `justfile` does not have (`just check`)
      Of a guide the base has, only the names the change brings. The base is the commit
      the branch left <ref> at (default `origin/main`, else `main`).

A path that holds a placeholder (`*`, `{name}`, `<name>`, `NNN`, `...`) is none, and one git
ignores is a build's. It does not see a path whose first folder does not exist either, a
file named with no folder, nor a skill, an agent or a section that is not there. A recipe is listed as not checked
where the `justfile` imports another, or is not there. Whether a name is
only an example is the reviewer's to say. A path that is no file (a deleted guide) is
skipped.

In GitHub Actions (`GITHUB_ACTIONS` is `true`) it reads the branch's last commit, not the
checkout, where a review puts the base's copy of `CLAUDE.md` and `.claude/`.

It reads the files and git, and writes nothing. Python 3.10 or later. Exit codes: 0 it ran,
the findings or "No finding." printed; 2 usage error, or no base to compare with.
"""

import argparse
import os
import posixpath
import re
import sys
from pathlib import Path

from check_base import Base, Stop, at_base, base_commit, git, guarded, project_root, tracked

PATH = re.compile(r"`((?:\.?[\w@-][\w.@-]*/)+[\w.@-]*)(?::\d+(?:-\d+)?)?`")
LINK = re.compile(r"\]\(<?([^)#\s>:]+)(?:#[^)\s]*)?>?(?:\s+\"[^\"]*\")?\)")
RECIPE = re.compile(r"`just ([a-z_][\w-]*)")
TYPED = re.compile(r"\s*(?:\$\s+)?just ([a-z_][\w-]*)")       # in a fenced block: a command, not a sentence
HEADER = re.compile(r"^@?([A-Za-z_][\w-]*)(?:\s+(?:[^:\n\"'`]|\"[^\"\n]*\"|'[^'\n]*'|`[^`\n]*`)*)?:(?!=)", re.M)
NO_PATH = re.compile(r"[*{}<>…$]|NNN|\.\.\.")


class Project:
    """The project as the branch has it: the checkout, or its last commit in GitHub Actions."""

    def __init__(self, root: Path):
        self.root, self.committed = root, os.environ.get("GITHUB_ACTIONS") == "true"
        listed = git(root, "ls-tree", "-r", "-z", "--name-only", "HEAD").stdout.decode(errors="surrogateescape").split("\0") if self.committed else tracked(root)
        self.files = set(filter(None, listed))
        self.folders = {"/".join(path.split("/")[:end]) for path in self.files for end in range(1, path.count("/") + 1)}

    def read(self, path: str) -> str | None:
        if self.committed:
            return at_base(self.root, "HEAD", path).decode(errors="replace") if path in self.files else None
        file = self.root / path
        return file.read_text(encoding="utf-8", errors="replace") if file.is_file() else None

    def has(self, path: str) -> bool:
        return path.rstrip("/") in self.files | self.folders or not self.committed and (self.root / path).exists()


def recipes(project: Project) -> set[str] | None:
    """The recipes and aliases of the `justfile`; None when they cannot all be known."""
    text = next(filter(None, map(project.read, ("justfile", "Justfile", ".justfile"))), None)
    if text is None or re.search(r"^(?:import|mod)\b", text, re.M):
        return None
    return set(HEADER.findall(text)) | set(re.findall(r"^alias\s+([\w-]+)", text, re.M))


def named(guide: str, text: str, tops: set[str]) -> list[tuple[int, str, str]]:
    """What a guide names: its line, `path` or `recipe`, and the path from the root or the recipe."""
    found, fenced = [], False
    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        elif fenced and (typed := TYPED.match(line)):
            found.append((number, "recipe", typed[1]))
        for path in PATH.findall(line):
            if path.split("/")[0] in tops:
                found.append((number, "path", path))
        for target in LINK.findall(line):
            path = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join(posixpath.dirname(guide), target))
            if path != "." and not path.startswith(".."):
                found.append((number, "path", path))
        found += [(number, "recipe", recipe) for recipe in RECIPE.findall(line)]
    return [one for one in found if not NO_PATH.search(one[2])]


def main() -> int:
    parser = argparse.ArgumentParser(prog="guides-check.py", description="What a guide names that does not exist.")
    parser.add_argument("--base", metavar="<ref>", help="the base branch (default `origin/main`, else `main`)")
    parser.add_argument("guides", nargs="+", metavar="<guide>")
    args = parser.parse_args()
    root = project_root()
    base = Base(root, base_commit(root, args.base))
    project = Project(root)
    tops = {path.split("/")[0] for path in project.files if "/" in path}
    known = recipes(project)

    def missing(kind: str, name: str) -> bool:
        if kind == "recipe":
            return known is not None and name not in known
        return not project.has(name) and all(git(root, "check-ignore", "-q", "--", one).returncode for one in {name, name.rstrip("/") + "/"})

    lines, unread = [], []
    for given in args.guides:
        file = Path(given).resolve()
        if not file.is_relative_to(root):
            raise Stop(f"{given} is not in the project")
        guide = file.relative_to(root).as_posix()
        text = project.read(guide)
        if text is None:
            continue
        had = {one[1:] for one in named(base.old_path(guide), (base.read(guide) or b"").decode(errors="replace"), tops)}
        gone = [one for one in named(guide, text, tops) if one[1:] not in had and missing(*one[1:])]
        lines += [f"{guide}:{number}: {'the recipe ' if kind == 'recipe' else ''}`{name}` does not exist" for number, kind, name in dict.fromkeys(gone)]
        if known is None:
            unread += [f"{guide}:{number}: `just {name}`" for number, kind, name in named(guide, text, tops) if kind == "recipe" and (kind, name) not in had]
    print("\n".join(lines or ["No finding."]))
    if unread:
        print("\nNot checked, with no `justfile` or one that imports another:\n" + "\n".join(unread))
    return 0


if __name__ == "__main__":
    sys.exit(guarded("guides-check", main))
