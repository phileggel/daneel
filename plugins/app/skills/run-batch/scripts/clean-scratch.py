#!/usr/bin/env python3
"""Empty the scratchpad of the session that ends a batch.

Everything in it goes, repositories made there included, but what is listed under `left:`:
- a repository with a remote that holds uncommitted or untracked work, a stash, or a commit
  its remote lacks; a remote that is itself a folder of the scratchpad is none;
- a worktree of a repository outside the scratchpad;
- a repository git cannot read;
- each `--keep <path>`.

Refused, nothing deleted: a path that is not a session's scratchpad (an absolute path to a
folder named `scratchpad`, of this user, no link) or that holds the folder it is run from.

Exit 0: emptied, all but what `--keep` names. Exit 3: something else is left, listed.
Exit 1: refused, or a file could not be deleted.

Use, from the project's checkout:
    python3 <skill>/scripts/clean-scratch.py <scratchpad> [--keep <path>]...
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path


class Stop(Exception):
    """Why nothing, or nothing more, is deleted."""


def git(repository: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(repository), *args], capture_output=True, text=True, errors="replace", check=False)
    if done.returncode != 0:
        raise Stop((done.stderr.strip() or "git failed").splitlines()[-1])
    return done.stdout


def made_here(repository: Path, url: str, scratchpad: Path) -> bool:
    """Whether a remote is a folder of the scratchpad, which goes with it."""
    return url.startswith(("/", ".", "file://")) and (repository / url.removeprefix("file://")).resolve().is_relative_to(scratchpad)


def work_in(repository: Path, scratchpad: Path) -> str:
    """What a repository holds that exists nowhere else; "": nothing."""
    try:
        if (repository / ".git").is_file():
            common = (repository / git(repository, "rev-parse", "--git-common-dir").strip()).resolve()
            return "" if common.is_relative_to(scratchpad) else "a worktree of a repository outside the scratchpad"
        urls = [line.split("\t", 1)[1].rsplit(" ", 1)[0] for line in git(repository, "remote", "-v").splitlines()]
        if all(made_here(repository, url, scratchpad) for url in urls):
            return ""
        if git(repository, "status", "--porcelain"):
            return "uncommitted work"
        if git(repository, "stash", "list"):
            return "a stash"
        # An empty repository has no HEAD to read.
        head = ["HEAD"] if git(repository, "for-each-ref", "--count=1") else []
        return "a commit its remote lacks" if head and git(repository, "rev-list", "-1", *head, "--branches", "--not", "--remotes") else ""
    except Stop as stop:
        return f"git cannot read it: {stop}"


def repositories(folder: Path):
    """Each repository under a folder, one inside another apart; a link is not followed."""
    for here, folders, files in os.walk(folder):
        if ".git" in folders or ".git" in files:
            folders.clear()
            yield Path(here)


def delete(path: Path, kept: set[Path]) -> None:
    if path in kept:
        return
    if path.is_dir() and not path.is_symlink():
        os.chmod(path, 0o700)  # a cache may be read-only
        if any(path in one.parents for one in kept):
            for held in list(path.iterdir()):
                delete(held, kept)
            return
        for here, folders, _ in os.walk(path):
            for name in folders:
                if not (inner := Path(here, name)).is_symlink():
                    os.chmod(inner, 0o700)
        shutil.rmtree(path)
    else:
        path.unlink()


def empty(scratchpad: Path, keep: list[Path]) -> list[str]:
    if (not scratchpad.is_absolute() or scratchpad.name != "scratchpad" or scratchpad.is_symlink() or not scratchpad.is_dir()
            or scratchpad.stat().st_uid != os.getuid()):
        raise Stop(f"{scratchpad} is not a session's scratchpad")
    scratchpad = scratchpad.resolve()
    if Path.cwd().is_relative_to(scratchpad):
        raise Stop("run it from the project's checkout, not from the scratchpad")
    left = {repository: why for repository in repositories(scratchpad) if (why := work_in(repository, scratchpad))}
    kept = set(left) | {path.resolve() for path in keep}
    for held in list(scratchpad.iterdir()):
        try:
            delete(held, kept)
        except OSError as error:
            raise Stop(f"{error.filename or held}: {error.strerror}") from error
    return [f"{repository}: {why}" for repository, why in sorted(left.items())]


def main() -> int:
    parser = argparse.ArgumentParser(prog="clean-scratch.py", description="Empty the scratchpad of the session that ends a batch.")
    parser.add_argument("scratchpad", type=Path)
    parser.add_argument("--keep", action="append", default=[], type=Path, metavar="<path>", help="a file or a folder that stays; once per path")
    args = parser.parse_args()
    try:
        left = empty(args.scratchpad, args.keep)
    except Stop as stop:
        print(f"clean-scratch: {stop}", file=sys.stderr)
        return 1
    for line in left:
        print(f"left: {line}")
    print("the scratchpad is emptied" + (", all but that" if left else ""))
    return 3 if left else 0


if __name__ == "__main__":
    sys.exit(main())
