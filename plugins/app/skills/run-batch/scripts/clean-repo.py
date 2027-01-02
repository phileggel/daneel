#!/usr/bin/env python3
"""Clean the repository at a batch's end: delete what is merged, list what is left.

Deleted, one line each:
- a branch, local or on `origin`, that a pull request of this repository merged, when it
  holds no commit that pull request did not: its tip is the merged head, or an ancestor of it;
- the worktree such a branch is checked out in, before it, when it holds nothing of its own:
  no change, no untracked file, and no ignored one but the folders a build makes (BUILT).

Never touched, listed under `left:`: uncommitted work, a stash, any other branch, any other
worktree. Kept too, though merged: the branch checked out here, one a pull request is open
from, and one that pull requests merge into. Dependabot's branches are neither read nor listed.
When it cannot tell, it keeps. A branch on `origin` is read again just before it is deleted,
and a worktree goes without `--force`.

Exit 0: nothing is left. Exit 3: something is, listed. Exit 1: git or GitHub could not be
read; nothing more is deleted.

`batch-end.sh` runs it. Alone, from the project's main checkout:
    python3 <skill>/scripts/clean-repo.py
"""

from __future__ import annotations

import json
import subprocess
import sys

MAIN = "main"
BUILT = {"target", "node_modules", "dist", "build", "coverage", "__pycache__", ".vite", ".venv", ".pytest_cache", ".ruff_cache"}


class Unread(Exception):
    """What git or GitHub did not answer."""


def run(*command: str) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(command, capture_output=True, text=True, check=False)
    except OSError as error:
        raise Unread(f"{command[0]}: {error.strerror}") from error


def read(*command: str) -> str:
    done = run(*command)
    if done.returncode != 0:
        raise Unread(f"{' '.join(command[:3])}: {(done.stderr.strip() or 'no answer').splitlines()[-1]}")
    return done.stdout


def pulls(side: str, branch: str) -> list[dict]:
    """The pull requests from (`--head`) or into (`--base`) a branch, a fork's apart."""
    try:
        found = json.loads(read("gh", "pr", "list", side, branch, "--state", "all", "--limit", "100",
                                "--json", "number,state,headRefOid,isCrossRepository"))
    except ValueError as error:
        raise Unread("gh pr list: no JSON") from error
    return [pull for pull in found if side == "--base" or not pull["isCrossRepository"]]


def merged_by(branch: str, tip: str) -> int | None:
    """The pull request that merged all the branch holds; None: kept."""
    own = pulls("--head", branch)
    if any(pull["state"] == "OPEN" for pull in own):
        return None
    for pull in own:
        if pull["state"] == "MERGED" and (tip == pull["headRefOid"]
                                          or run("git", "merge-base", "--is-ancestor", tip, pull["headRefOid"]).returncode == 0):
            return None if pulls("--base", branch) else pull["number"]
    return None


def worktrees() -> list[dict]:
    """Every worktree but the main one: `path`, `branch` (None: detached), `locked`, `lost` (its folder is not there)."""
    found = []
    for block in read("git", "worktree", "list", "--porcelain", "-z").split("\0\0"):
        lines = [line for line in block.split("\0") if line]
        if lines:
            held = dict((line.split(" ", 1) + [""])[:2] for line in lines)
            found.append({"path": held["worktree"], "locked": "locked" in held, "lost": "prunable" in held,
                          "branch": held["branch"].removeprefix("refs/heads/") if "branch" in held else None})
    return found[1:]


def own_files(path: str) -> list[str]:
    """What a worktree holds that deleting it would lose."""
    entries = read("git", "-C", path, "status", "--porcelain", "-z", "--untracked-files=all", "--ignored=matching").split("\0")
    return [entry[3:] for entry in entries if entry and not (
        entry.startswith("!! ") and entry.endswith("/") and entry[3:].rstrip("/").split("/")[-1] in BUILT)]


def refs(under: str) -> dict[str, str]:
    """Each branch under a ref folder, with its tip; a symbolic one (`origin/HEAD`) apart."""
    found = {}
    for line in read("git", "for-each-ref", "--format=%(objectname) %(refname) %(symref)", under).splitlines():
        tip, name, *symbolic = line.split(" ")
        if not any(symbolic):
            found[name.removeprefix(under)] = tip
    return found


def clean() -> tuple[list[str], list[str]]:
    """(what was deleted, what is left), one line each."""
    gone, left = [], []
    top = read("git", "rev-parse", "--show-toplevel").strip()
    here = run("git", "symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip()
    read("git", "fetch", "--quiet", "--prune", "origin")
    local, remote = refs("refs/heads/"), refs("refs/remotes/origin/")
    branches = {name for name in local.keys() | remote.keys() if name != MAIN and not name.startswith("dependabot/")}
    merged = {(name, tip): merged_by(name, tip) for name in sorted(branches)
              for tip in {held[name] for held in (local, remote) if name in held}}

    if here != MAIN:
        left.append(f"{MAIN} is not checked out: {here or 'no branch'} is")
    if MAIN in local and local[MAIN] != remote.get(MAIN):
        left.append(f"{MAIN} is not even with origin/{MAIN}")
    changed = [entry for entry in read("git", "status", "--porcelain", "-z").split("\0") if entry]
    if changed:
        left.append(f"uncommitted or untracked: {len(changed)} file(s)")
    left += [f"stash: {line}" for line in read("git", "stash", "list").splitlines()]

    held = {here}
    for tree in worktrees():
        name, path = tree["branch"], tree["path"]
        number = merged.get((name, local.get(name, ""))) if name else None
        why = ("it is the one in use" if path == top else "locked" if tree["locked"] else "its folder is gone (`git worktree prune` forgets it)" if tree["lost"] else "no branch" if not name
               else f"{name} is not merged" if number is None else "")
        if not why:
            own = own_files(path)
            why = f"{name} is merged, but it holds {', '.join(own[:3])}{' and more' if len(own) > 3 else ''}" if own else ""
        if not why:
            done = run("git", "worktree", "remove", path)
            why = f"git refused: {done.stderr.strip()}" if done.returncode else ""
        if why:
            left.append(f"worktree {path}: {why}")
            held.add(name)
        else:
            gone.append(f"worktree {path}")

    for name in sorted(branches):
        for where, tips in (("", local), ("origin/", remote)):
            if name not in tips or (not where and name == here):
                continue
            number = merged[name, tips[name]]
            if number is None:
                left.append(f"branch {where}{name}: no pull request merged all it holds")
            elif name in held:
                left.append(f"branch {where}{name}: merged, but checked out")
            else:
                if where and read("git", "ls-remote", "origin", f"refs/heads/{name}").split("\t")[0] != tips[name]:
                    left.append(f"branch {where}{name}: it moved while it was read")
                    continue
                done = run("git", "push", "--quiet", "--delete", "origin", name) if where else run("git", "branch", "--quiet", "-D", "--", name)
                if done.returncode:
                    left.append(f"branch {where}{name}: merged, but not deleted: {(done.stderr.strip() or 'no reason given').splitlines()[-1]}")
                else:
                    gone.append(f"branch {where}{name} (PR #{number})")
    return gone, left


def main() -> int:
    try:
        gone, left = clean()
    except Unread as unread:
        print(f"clean-repo: {unread}", file=sys.stderr)
        return 1
    for line in gone:
        print(f"deleted: {line}")
    for line in left:
        print(f"left: {line}")
    if not left:
        print("clean: nothing is left")
    return 3 if left else 0


if __name__ == "__main__":
    sys.exit(main())
