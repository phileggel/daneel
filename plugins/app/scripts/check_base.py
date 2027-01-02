"""check_base.py — what `size-check.py`, `arch-check.py`, `infra-check.py`,
`security-check.py`, `guides-check.py` and `outline.py` share: the checkout, the base the checks compare with, their settings, how a line is read and how a
file's size is counted. A module, not a command: the scripts import it from their own
folder.

The base is the commit the branch left the base branch at, so a file the branch did not
touch is never a failure. Settings are read from that commit's `.claude/daneel.json`, so
a branch cannot loosen its own gate: a change to them counts once merged.
"""

import argparse
import fnmatch
import json
import re
import subprocess
import sys
import traceback
from collections import Counter
from pathlib import Path


class Stop(Exception):
    """The check cannot run; the message says why and what to do."""


def guarded(name: str, check) -> int:
    """The check's exit code; 2 when it could not run, an error of its own included, so
    that 1 always means a rule is broken."""
    try:
        return check()
    except Stop as stop:
        print(f"{name}: {stop}", file=sys.stderr)
    except Exception:  # noqa: BLE001 - whatever it is, the check did not run
        traceback.print_exc()
        print(f"{name}: it stopped on the error above, which is this script's, not the project's", file=sys.stderr)
    return 2


def git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, check=False)


def project_root() -> Path:
    top = git(Path.cwd(), "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        raise Stop("not in a git checkout")
    return Path(top.stdout.decode().strip())


def base_commit(root: Path, ref: str | None) -> str:
    """The commit the branch left the base at: <ref>, else `origin/main`, else `main`."""
    for candidate in [ref] if ref else ["origin/main", "main"]:
        if git(root, "rev-parse", "--verify", "--quiet", f"{candidate}^{{commit}}").returncode == 0:
            base = git(root, "merge-base", "HEAD", candidate)
            if base.returncode == 0:
                return base.stdout.decode().strip()
            raise Stop(f"{candidate} and this branch share no commit: fetch the whole history (`fetch-depth: 0`)")
    raise Stop(f"no base to compare with: {ref or 'origin/main or main'} is no commit here; fetch it, or pass --base <ref>")


def at_base(root: Path, base: str, path: str) -> bytes | None:
    """The file as the base has it, or None."""
    shown = git(root, "show", f"{base}:{path}")
    return shown.stdout if shown.returncode == 0 else None


def files_at(root: Path, commit: str, wanted) -> dict[str, str]:
    """Path → text, for each file of the commit whose path is `wanted`, read by one git."""
    listed = git(root, "ls-tree", "-r", "-z", commit).stdout.decode(errors="surrogateescape").split("\0")
    entries = [(line.split("\t", 1)[1], line.split()[2]) for line in listed if line and line.split()[1] == "blob"]
    entries = [(path, blob) for path, blob in entries if wanted(path)]
    asked = "".join(f"{blob}\n" for _, blob in entries).encode()
    given = subprocess.run(["git", "cat-file", "--batch"], cwd=root, input=asked, capture_output=True, check=True).stdout
    files, start = {}, 0
    for path, _ in entries:
        end = given.index(b"\n", start)
        size = int(given[start:end].split()[2])
        files[path] = given[end + 1:end + 1 + size].decode(errors="replace")
        start = end + size + 2
    return files


def tracked(root: Path, *folders: str) -> list[str]:
    """The files of those folders that git tracks or would track, and that exist."""
    listed = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *folders)
    paths = set(filter(None, listed.stdout.decode(errors="surrogateescape").split("\0")))
    return sorted(path for path in paths if (root / path).is_file())


def renamed(root: Path, base: str) -> dict[str, str]:
    """New path → old path, for each file git reads as renamed since the base. Git reads
    a rename once the new path is staged or committed."""
    listed = git(root, "diff", "-M", "--name-status", "-z", "--diff-filter=R", base, "--")
    fields = listed.stdout.decode(errors="surrogateescape").split("\0")
    return {fields[index + 2]: fields[index + 1] for index in range(0, len(fields) - 2, 3)}


class Base:
    """A file as the base has it, under its old path when git reads it as renamed."""

    def __init__(self, root: Path, commit: str):
        self.root, self.commit, self.moves, self.read_once = root, commit, None, {}

    def old_path(self, path: str) -> str:
        """The path the base has the file at; the same one when git reads no rename."""
        if self.moves is None:
            self.moves = renamed(self.root, self.commit)
        return self.moves.get(path, path)

    def read(self, path: str) -> bytes | None:
        if path not in self.read_once:
            before = at_base(self.root, self.commit, path)
            if before is None and self.old_path(path) != path:
                before = at_base(self.root, self.commit, self.old_path(path))
            self.read_once[path] = before
        return self.read_once[path]


def load_settings(root: Path, base: str, section: str, defaults: dict) -> dict:
    """The defaults, overridden key by key by `section` of the base's `.claude/daneel.json`."""
    return settings_from(at_base(root, base, ".claude/daneel.json"), " on the base", section, defaults)


def local_settings(root: Path, section: str, defaults: dict) -> dict:
    """The same, from the working tree's `.claude/daneel.json`: for a report, never a gate."""
    path = root / ".claude" / "daneel.json"
    return settings_from(path.read_bytes() if path.is_file() else None, "", section, defaults)


def settings_from(text: bytes | None, where: str, section: str, defaults: dict) -> dict:
    try:
        own = json.loads(text).get(section, {}) if text else {}
    except (json.JSONDecodeError, AttributeError, UnicodeDecodeError) as error:
        raise Stop(f".claude/daneel.json{where} is not a JSON object: {error}") from error
    if not isinstance(own, dict):
        raise Stop(f"{section} in .claude/daneel.json is not a JSON object")
    unknown = set(own) - set(defaults)
    if unknown:
        raise Stop(f"unknown settings under {section} in .claude/daneel.json: {', '.join(sorted(unknown))}")
    return {**defaults, **own}


# ------------------------------------------------------------ more than on the base

# A place a rule is broken: its line, what to do, and the text that tells it from another.
Place = tuple[int, str, str]


def key(place: Place) -> tuple[str, str]:
    """What tells a place from another when its line number moved."""
    return place[1], " ".join(place[2].split())


def new_places(places: list[Place], old: list[Place]) -> list[Place]:
    """The places the base does not have; none while the file has no more than on the base."""
    if len(places) <= len(old):
        return []
    left = Counter(key(place) for place in old)
    new = []
    for place in places:
        if left[key(place)]:
            left[key(place)] -= 1
        else:
            new.append(place)
    return new


# ------------------------------------------------------- checks that each have a name

Files = dict[str, str]
Found = list[tuple[str, Place]]


def exempt_of(settings: dict, section: str, names) -> dict:
    """The `exempt` of the section, once it is check → paths and names checks that exist."""
    exempt = settings["exempt"]
    if not isinstance(exempt, dict) or not all(
        isinstance(paths, list) and all(isinstance(path, str) for path in paths) for paths in exempt.values()
    ):
        raise Stop(f"{section}.exempt in .claude/daneel.json is not an object of check to paths")
    unknown = set(exempt) - set(names)
    if unknown:
        raise Stop(f"{section}.exempt in .claude/daneel.json names no check of this script: {', '.join(sorted(unknown))}")
    return exempt


def places_by_file(found: Found) -> dict[str, list[Place]]:
    places: dict[str, list[Place]] = {}
    for path, place in found:
        places.setdefault(path, []).append(place)
    return places


def run_named_checks(name: str, about: str, checks: dict, wanted, settings_of) -> int:
    """A script whose checks each read the files they want together, `(files, settings) ->
    Found`, and compare with the base: its command line, its failures, its exit code."""
    parser = argparse.ArgumentParser(prog=f"{name}.py", description=about)
    parser.add_argument("--base", metavar="<ref>", help="the base branch (default `origin/main`, else `main`)")
    args = parser.parse_args()
    root = project_root()
    base = base_commit(root, args.base)
    settings = settings_of(root, base)
    exempt = exempt_of(settings, name, checks)
    now = {path: (root / path).read_text(encoding="utf-8", errors="replace") for path in tracked(root) if wanted(path)}
    found = {check: places_by_file(check_files(now, settings)) for check, check_files in checks.items()}
    then = files_at(root, base, wanted) if any(found.values()) else {}
    moves = renamed(root, base)
    failures = []
    kept = added = 0
    for check, places_now in found.items():
        try:
            before = places_by_file(checks[check](then, settings)) if places_now else {}
        except Stop:        # a file the base has unreadable, which the branch mends
            before = {}
        for path, places in sorted(places_now.items()):
            if any(fnmatch.fnmatchcase(path, pattern) for pattern in exempt.get(check, [])):
                continue
            new = new_places(places, before.get(moves.get(path, path), []))
            kept += len(places) - len(new)
            added += len(new)
            failures += [f"{path}:{number}: {message} ({check})" for number, message, _ in new]
    for failure in failures:
        print(failure)
    if failures:
        print(f"{name}: {added} places to fix, in {len(now)} files read.")
        return 1
    print(f"{name}: no failure. {len(now)} files read, {kept} places kept from the base and none added.")
    return 0


# ------------------------------------------------------------------ a file's size

# What a project may set in `.claude/daneel.json` under `size-check`, with its default.
SIZE_SETTINGS = {
    "rust": 600,
    "frontend": 300,
    "generated": ["src/bindings.ts"],
    "exempt": {},
}


def size_settings(settings: dict) -> dict:
    """The `size-check` settings, once each has the shape its readers count on."""
    for kind in ("rust", "frontend"):
        if type(settings[kind]) is not int or settings[kind] < 1:
            raise Stop(f"size-check.{kind} in .claude/daneel.json is not a number of lines")
    generated = settings["generated"]
    if not isinstance(generated, list) or not all(isinstance(path, str) for path in generated):
        raise Stop("size-check.generated in .claude/daneel.json is not a list of paths")
    exempt = settings["exempt"]
    if not isinstance(exempt, dict) or not all(isinstance(why, str) and why.strip() for why in exempt.values()):
        raise Stop("size-check.exempt in .claude/daneel.json is not an object of path to the reason it has no ceiling")
    return settings


def kind_of(path: str, generated: list[str]) -> str | None:
    """`rust`, `frontend`, or None for a file that has no ceiling."""
    if path.startswith("src-tauri/src/") and path.endswith(".rs"):
        return None if path.endswith("_tests.rs") else "rust"
    if path.startswith("src/") and path.endswith((".ts", ".tsx")):
        if path.endswith((".test.ts", ".test.tsx")) or any(fnmatch.fnmatchcase(path, name) for name in generated):
            return None
        return "frontend"
    return None


def lines(data: bytes) -> int:
    return data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)


# ------------------------------------------------------------------ reading a line

def without_comments(line: str) -> str:
    """The line up to its `//` comment, a `/* … */` of the line removed; nothing for a
    comment line. A `//` inside a string literal (a URL) is no comment."""
    line = re.sub(r"/\*.*?\*/", "", line)
    if line.lstrip().startswith(("//", "/*", "*")):
        return ""
    quote = None
    index = 0
    while index < len(line):
        char = line[index]
        if quote:
            if char == "\\":
                index += 2
                continue
            if char == quote:
                quote = None
        elif char in "\"'`":
            quote = char
        elif line.startswith("//", index):
            return line[:index]
        index += 1
    return line


def without_strings(line: str) -> str:
    """The line with the content of its string literals removed."""
    return re.sub(r'"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'|`(?:[^`\\]|\\.)*`', '""', line)


def code_lines(text: str):
    """(line number, line without its comment) for each line."""
    for number, line in enumerate(text.splitlines(), 1):
        yield number, without_comments(line)


def production_lines(rust: str):
    """(line number, line) for everything outside a `#[cfg(test)]` item. The item is hidden
    whole: to the brace that closes its block, braces counted, or to its `;` when it has
    no block (`mod tests;`, a `use`)."""
    lines = rust.splitlines()
    index = 0
    while index < len(lines):
        if lines[index].strip() == "#[cfg(test)]":
            index += 1
            depth = 0
            opened = False
            while index < len(lines):
                code = without_strings(without_comments(lines[index]))
                depth += code.count("{") - code.count("}")
                opened = opened or "{" in code
                index += 1
                if depth <= 0 and (opened or code.rstrip().endswith(";")):
                    break
            continue
        yield index + 1, without_comments(lines[index])
        index += 1
