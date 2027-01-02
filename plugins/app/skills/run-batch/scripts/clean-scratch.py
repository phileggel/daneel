#!/usr/bin/env python3
"""Empty the scratchpad of the session that ends a batch.

Everything in it goes, repositories made there included, but what is listed under `left:`:
- a repository with a remote, or a worktree of one, that holds uncommitted or untracked work, a
  stash, or a commit its remote lacks, wherever it is, and with a worktree the repository that
  holds its commits; a remote that is a repository of the scratchpad counts only when it has
  such a remote itself, and a repository inside one that has a remote counts as it does;
- a bare repository with a remote: nothing in it tells a commit its remote lacks;
- a worktree of a repository outside the scratchpad, a repository with a worktree outside it;
- a repository that has a remote, and a setting of its own that git does not write when it
  clones: reading its state could run a command, or fetch;
- a repository git cannot read;
- each `--keep <path>`.

Refused, nothing deleted: a path that is not a session's scratchpad (an absolute path to a
folder named `scratchpad` under Claude Code's `claude-<user id>`, of this user, no link, in no
checkout) or that holds the folder it is run from.

Exit 0: emptied, all but what `--keep` names. Exit 3: something else is left, listed.
Exit 1: refused, or a file could not be deleted.

Use, from the project's checkout:
    python3 <skill>/scripts/clean-scratch.py <scratchpad> [--keep <path>]...
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


# What git and Git LFS write in a clone's own settings, and the hooks' folder, which `git`
# below overrides. Any other can make git run a command or fetch.
ORDINARY = re.compile(
    r"core\.(repositoryformatversion|filemode|bare|logallrefupdates|ignorecase|precomposeunicode|symlinks|worktree|hookspath|sparsecheckout|sparsecheckoutcone)"
    r"|extensions\.(objectformat|refstorage|worktreeconfig)"
    r"|remote\..+\.(url|fetch|tagopt)|branch\..+\.(remote|merge|rebase)"
    r"|submodule\.(active|.+\.(url|active))|user\.(name|email)|lfs\.repositoryformatversion"
)


class Stop(Exception):
    """Why nothing, or nothing more, is deleted."""


def git(repository: Path, *args: str) -> str:
    """Git on this very repository: an invalid one fails, and never answers for the one around it."""
    place = [f"--git-dir={repository / '.git'}", f"--work-tree={repository}"] if os.path.lexists(repository / ".git") else [f"--git-dir={repository}"]
    # A downloaded repository may bring hooks.
    done = subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-C", str(repository), *place, *args],
                          capture_output=True, text=True, errors="replace", check=False)
    if done.returncode != 0:
        raise Stop((done.stderr.strip() or "git failed").splitlines()[-1])
    return done.stdout


def comes_from_outside(repository: Path, scratchpad: Path, seen: tuple[Path, ...] = ()) -> bool:
    """Whether a remote, or a remote's own, is no repository of the scratchpad: then its work is no trial's."""
    for line in git(repository, "remote", "-v").splitlines():
        url = line.split("\t", 1)[1].rsplit(" ", 1)[0].removeprefix("file://")
        source = (repository / url).resolve()
        if not url.startswith(("/", ".")) or not source.is_relative_to(scratchpad) or not source.is_dir():
            return True
        if source not in seen and comes_from_outside(source, scratchpad, (*seen, source)):
            return True
    return False


def work_in(repository: Path, scratchpad: Path) -> tuple[str, Path]:
    """(what a repository holds that exists nowhere else, "": nothing; the folder that holds its commits)."""
    home = repository
    try:
        if (repository / ".git").is_file():  # a worktree, a submodule
            common = Path(git(repository, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()).resolve()
            if not common.is_relative_to(scratchpad):
                return "a worktree of a repository outside the scratchpad", home
            home = common.parent if common.name == ".git" else common
        trees = [Path(line.removeprefix("worktree ")) for line in git(repository, "worktree", "list", "--porcelain").splitlines() if line.startswith("worktree ")]
        if any(tree.exists() and not tree.resolve().is_relative_to(scratchpad) for tree in trees):
            return "a worktree of it is outside the scratchpad", home
        # One inside a clone holds the clone's work, which the clone's own state does not show.
        around = [above for above in repository.parents if above.is_relative_to(scratchpad) and (above / ".git").exists()]
        if not any(comes_from_outside(one, scratchpad) for one in (home, *around)):
            return "", home
        if not (repository / ".git").exists():
            return "a bare repository, which cannot tell a commit its remote lacks", home
        for line in git(repository, "config", "--show-scope", "--name-only", "--list").splitlines():
            scope, _, name = line.partition("\t")
            if scope in ("local", "worktree") and not ORDINARY.fullmatch(name):
                return f"its settings hold {name}, and its state is read only with those git writes itself", home
        if git(repository, "status", "--porcelain", "--untracked-files=normal", "--ignore-submodules=dirty"):
            return "uncommitted work", home
        if git(repository, "for-each-ref", "refs/stash"):
            return "a stash", home
        # An empty repository has no HEAD to read.
        if git(repository, "for-each-ref", "--count=1") and git(repository, "rev-list", "-1", "HEAD", "--branches", "--tags", "--not", "--remotes"):
            return "a commit its remote lacks", home
        return "", home
    except Stop as stop:
        return f"git cannot read it: {stop}", home


def repositories(folder: Path):
    """Each repository under a folder, the folder and one inside another included; a link is not followed."""
    for here, folders, files in os.walk(folder):
        if ".git" in folders or ".git" in files:
            yield Path(here)
        elif "HEAD" in files and {"objects", "refs"} <= set(folders):
            yield Path(here)
            folders.clear()
        folders[:] = [name for name in folders if name != ".git"]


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
    if (not scratchpad.is_absolute() or scratchpad.name != "scratchpad" or f"claude-{os.getuid()}" not in scratchpad.resolve().parts or scratchpad.is_symlink() or not scratchpad.is_dir()
            or scratchpad.stat().st_uid != os.getuid() or any((above / ".git").exists() for above in scratchpad.resolve().parents)):
        raise Stop(f"{scratchpad} is not a session's scratchpad")
    scratchpad = scratchpad.resolve()
    if Path.cwd().is_relative_to(scratchpad):
        raise Stop("run it from the project's checkout, not from the scratchpad")
    left, kept = {}, {path.resolve() for path in keep}
    for repository in repositories(scratchpad):
        why, home = work_in(repository, scratchpad)
        if why:
            left[repository] = why
            kept |= {repository, home}
    for held in [] if scratchpad in kept else list(scratchpad.iterdir()):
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
