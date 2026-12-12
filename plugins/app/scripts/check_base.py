"""check_base.py — what `size-check.py` and `arch-check.py` share: the checkout, the base
they compare with, and their settings. A module, not a command: both scripts import it
from their own folder.

The base is the commit the branch left the base branch at, so a file the branch did not
touch is never a failure. Settings are read from that commit's `.claude/daneel.json`, so
a branch cannot loosen its own gate: a change to them counts once merged.
"""

import json
import subprocess
import sys
import traceback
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

    def read(self, path: str) -> bytes | None:
        if path not in self.read_once:
            before = at_base(self.root, self.commit, path)
            if before is None:
                if self.moves is None:
                    self.moves = renamed(self.root, self.commit)
                if path in self.moves:
                    before = at_base(self.root, self.commit, self.moves[path])
            self.read_once[path] = before
        return self.read_once[path]


def load_settings(root: Path, base: str, section: str, defaults: dict) -> dict:
    """The defaults, overridden key by key by `section` of the base's `.claude/daneel.json`."""
    text = at_base(root, base, ".claude/daneel.json")
    try:
        own = json.loads(text).get(section, {}) if text else {}
    except (json.JSONDecodeError, AttributeError) as error:
        raise Stop(f".claude/daneel.json on the base is not a JSON object: {error}") from error
    if not isinstance(own, dict):
        raise Stop(f"{section} in .claude/daneel.json is not a JSON object")
    unknown = set(own) - set(defaults)
    if unknown:
        raise Stop(f"unknown settings under {section} in .claude/daneel.json: {', '.join(sorted(unknown))}")
    return {**defaults, **own}
