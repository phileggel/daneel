#!/usr/bin/env python3
"""Push the task's branch once the checks of the common rules pass, and hold its first
push while another pull request is open or the branch is behind `main`.

Run-entry pushes with it (Step 8, loop § 7). Every push runs the plugin's `checks.py`
first: a `fixup!` pushed after the first push is checked as the first commit was, and a
fault the checks find costs no round of CI. A branch pushed beside an open pull request
is behind `main` once that one lands. The agent may not force-push, so the landing script
rebases the branch and CI, with its reviewers, runs a second time. Held here, the branch
is rebased locally once the other pull request has landed, and CI runs once. A first push
of a branch that does not hold the head of `origin/main`, fetched then, is held for the
same reason, except when `main` moved by record files only (`run-entry.record_paths`),
after which the landing script asks for no new run.

A first push folds the branch's `fixup!` commits into the commits they name, before the
checks. Pushed as they are, they would be folded by the landing script, and CI would run
again on a tree it has passed. The fold stays on the commit the branch left `origin/main`
at. A later push folds them too when the branch holds several commits beside them, since
GitHub cannot squash such a branch: the folded branch is pushed with a lease on the head
the remote was read at, and only when the local branch holds that head, so no commit of
the remote is lost. A later push that is not made leaves the branch as it was. A fold
that fails on a later push stops nothing: the branch is pushed as it is, and the landing
script folds it. A later push of a branch of one commit folds nothing: GitHub's squash
takes its `fixup!` commits.

Use:  python3 push.py                 push the current branch
      python3 push.py --beside 917    its first push, beside pull request 917
Exit: 0 pushed
      1 not pushed: a pull request is open and the remote does not hold the branch yet
        (each one is printed, then what to do), or `main` has moved since the branch left it
      2 not pushed: `main` or no branch is checked out, git or GitHub could not be read,
        a `fixup!` could not be folded (the branch is as it was), or git refused the push
        (the reason is printed, then what to do)
      3 not pushed: `checks.py` failed: it refuses the branch, or did not run (what it
        printed, then what to do)

A first push is one of a branch the remote does not hold (`git ls-remote`); any later
push is made without a look at the pull requests. Dependabot's pull requests hold
nothing. `--beside`, which may be given several times, names an open pull request that
is not this session's to land: the owner's, another session's, one that waits on the
owner. It holds nothing either, but a branch behind `main` is still held, and the task's pull request says so in its body. A push
that is held runs no check. The pushes are `git push -u origin HEAD` and, after a later
push's fold, `git push --force-with-lease=<branch>:<the remote's head> origin <branch>`.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import merge

PUSHED, HELD, NOT_PUSHED, REFUSED = 0, 1, 2, 3

MAIN = "main"
DEPENDABOT_LOGINS = ("app/dependabot", "dependabot[bot]")
PUSH = ["git", "push", "-u", "origin", "HEAD"]
# The plugin's own checks of the common rules: `scripts/checks.py`, three folders up.
CHECKS = [sys.executable, str(Path(__file__).resolve().parents[3] / "scripts" / "checks.py")]
AGAIN = f"python3 {Path(__file__).resolve()}"
# `git ls-remote --exit-code` answers 2 when the remote holds no such branch.
NO_SUCH_BRANCH = 2
# The todo list a rebase proposes is taken as it is: nobody edits it.
ENV = {**os.environ, "GIT_SEQUENCE_EDITOR": "true"}
# What the agent types when a fold conflicts. Run-entry's `allowed-tools` holds the two
# commands whole, so nothing in them varies.
REBASE = "git -c sequence.editor=true -c core.editor=true rebase"
FOLD_PREFIXES = ("fixup! ", "squash! ", "amend! ")


class Unread(Exception):
    """Git or GitHub gave no answer to act on."""


class Unfolded(Exception):
    """A commit that asks to be folded was not; the message says what to do."""


def run(command: list[str]) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=120, env=ENV)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Unread(f"`{' '.join(command)}` did not run: {error}") from error


def read(command: list[str], *accepted: int) -> subprocess.CompletedProcess:
    """The command's result, when it ended with 0 or one of the accepted codes."""
    result = run(command)
    if result.returncode not in (0, *accepted):
        raise Unread(f"`{' '.join(command)}` failed: {result.stderr.strip() or result.returncode}")
    return result


def open_beside(beside: list[int]) -> list[dict]:
    """The open pull requests that hold a first push: all but Dependabot's and those named."""
    listed = read(["gh", "pr", "list", "--state", "open", "--limit", "100", "--json", "number,title,headRefName,author"])
    try:
        pulls = json.loads(listed.stdout)
        return [pull for pull in pulls
                if (pull.get("author") or {}).get("login") not in DEPENDABOT_LOGINS and pull["number"] not in beside]
    except (ValueError, TypeError, KeyError, AttributeError) as error:
        raise Unread(f"`gh pr list` gave no list of pull requests: {error}") from error


def behind() -> int:
    """How many commits of `main` the branch lacks, `main` fetched first; 0 too when they
    change record files only."""
    read(["git", "fetch", "--quiet", "origin", MAIN])
    missing = int(read(["git", "rev-list", "--count", "HEAD..origin/main"]).stdout)
    if not missing:
        return 0
    base = read(["git", "merge-base", "origin/main", "HEAD"]).stdout.strip()
    moved = read(["git", "diff", "--name-only", "--no-renames", "-z", base, "origin/main"]).stdout.split("\0")
    try:
        records = merge.settings(merge.root())["record_paths"]
    except SystemExit as error:  # it has said which setting
        raise Unread("the project's settings could not be read") from error
    return 0 if merge.record_files_only([name for name in moved if name], records) else missing


def to_fold(base: str) -> list[str]:
    """Titles of the branch's commits since `base` that ask to be folded into another."""
    titles = read(["git", "log", "--format=%s", f"{base}..HEAD"]).stdout.splitlines()
    return [title for title in titles if title.startswith(FOLD_PREFIXES)]


def fold_fixups(several: bool = False) -> str | None:
    """Fold each `fixup!` commit into the commit it names, on the base the branch has, and
    return the head the branch had; None when nothing was folded. With `several`, only a
    branch that holds several commits beside them is folded. A fold that does not succeed
    leaves the branch as it was, and raises Unfolded."""
    base = read(["git", "merge-base", "origin/main", "HEAD"]).stdout.strip()
    titles = to_fold(base)
    if not titles:
        return None
    # A merge commit is no commit of the entry: a branch of one commit that merged `main` stays one.
    if several and len(read(["git", "rev-list", "--no-merges", f"{base}..HEAD"]).stdout.split()) - len(titles) < 2:
        return None
    # As the landing script does: the other two would push a message nobody has read.
    unreadable = [title for title in titles if not title.startswith("fixup! ")]
    if unreadable:
        raise Unfolded("\n".join(["the branch carries squash! or amend! commits, and only fixup! commits are folded:",
                                  *(f"  {title}" for title in unreadable),
                                  "Carry each one's change as `git commit --fixup <sha>` instead, then:"]))
    before = read(["git", "rev-parse", "HEAD"]).stdout.strip()
    try:
        # Without a stash, whatever the user's settings, git refuses to start on uncommitted
        # changes, so the reset below loses none.
        read(["git", "rebase", "--interactive", "--autosquash", "--no-autostash", base])
    except Unread as error:
        # Fails when no rebase started: then there is nothing to undo.
        run(["git", "rebase", "--abort"])
        kept = run(["git", "rev-parse", "HEAD"]).stdout.strip() == before
        raise Unfolded("\n".join([f"the fixup! commits could not be folded: {error}",
                                  "The branch is as it was." if kept else f"The branch was at {before}: see `git status` first.",
                                  "Changes not committed: commit them, then run the last line. A conflict: fold by hand:",
                                  f"    {REBASE} --interactive --autosquash --keep-base origin/main",
                                  "At each conflict, resolve it, `git add` its files, and:",
                                  f"    {REBASE} --continue",
                                  "Then:"])) from error
    unfolded = to_fold(base)
    if unfolded:
        read(["git", "reset", "--quiet", "--hard", before])
        raise Unfolded("\n".join(["these fixup! commits name no commit of the branch, which is as it was:",
                                  *(f"  {title}" for title in unfolded),
                                  "Give each the exact title of the commit it fixes (`git commit --fixup <sha>` does), then:"]))
    # The rebase flattens a merge commit and drops what only it holds.
    if read(["git", "rev-parse", "HEAD^{tree}"]).stdout != read(["git", "rev-parse", f"{before}^{{tree}}"]).stdout:
        read(["git", "reset", "--quiet", "--hard", before])
        raise Unfolded("the fold would change the files, so the branch is as it was: a merge commit of the branch holds"
                       "\nchanges of its own. Stop and report it to the owner. Once the branch holds no such commit:")
    print(f"push.py: {len(titles)} fixup! commit(s) folded into the commits they name")
    return before


def as_it_was(unfolded: str | None) -> None:
    """Undo a later push's fold when the push is not made: the remote still holds the
    commits as they were, and the next run must find them in the branch. The fold started
    with nothing uncommitted and left the files unchanged, so the reset loses nothing."""
    if unfolded:
        run(["git", "reset", "--quiet", "--hard", unfolded])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--beside", type=int, action="append", default=[], metavar="<number>",
                        help="an open pull request that is not this session's to land")
    args = parser.parse_args(argv)
    try:
        branch = read(["git", "branch", "--show-current"]).stdout.strip()
        if branch in ("", MAIN):
            print(f"push.py: not pushed: {'no branch' if not branch else f'`{MAIN}`'} is checked out, and only a task's branch is pushed",
                  file=sys.stderr)
            return NOT_PUSHED
        # The full ref: a bare name is a pattern, which `other/<branch>` would match too.
        on_remote = read(["git", "ls-remote", "--exit-code", "origin", f"refs/heads/{branch}"], NO_SUCH_BRANCH)
        first = on_remote.returncode == NO_SUCH_BRANCH
        remote_head = "" if first else (on_remote.stdout.split() or [""])[0]
        held_by = open_beside(args.beside) if first else []
        missing = behind() if first and not held_by else 0
    except Unread as error:
        print(f"push.py: not pushed: {error}", file=sys.stderr)
        return NOT_PUSHED
    if held_by:
        numbers = " ".join(f"--beside {pull['number']}" for pull in held_by)
        print(f"push.py: not pushed: `{branch}` is not on the remote yet, and a pull request is open:")
        for pull in held_by:
            print(f"  #{pull['number']} {pull.get('title', '')} ({pull.get('headRefName', '')})")
        print("One that is this session's: land it first, then rebase this branch onto `main` and push, each its own call:")
        print("    git pull --rebase origin main")
        print(f"    {AGAIN}")
        print("One that is not (the owner's, another session's, one that waits on the owner) holds nothing:"
              " name it, and say so in this task's pull request body:")
        print(f"    {AGAIN} {numbers}")
        return HELD
    again = " ".join([AGAIN, *(f"--beside {number}" for number in args.beside)])
    if missing:
        print(f"push.py: not pushed: `{branch}` lacks {missing} commit(s) of `main`, and CI would run again once it is rebased."
              " Rebase it and push, each its own call:")
        print("    git pull --rebase origin main")
        print(f"    {again}")
        return HELD
    unfolded = None  # the head a later push's fold rewrote: the branch returns to it unless pushed
    try:
        if first:
            fold_fixups()
        elif remote_head and run(["git", "merge-base", "--is-ancestor", remote_head, "HEAD"]).returncode == 0:
            head = read(["git", "rev-parse", "HEAD"]).stdout
            try:
                unfolded = fold_fixups(several=True)
            except Unfolded as error:
                # The remote holds these commits: once folded by hand, only a forced push
                # would take the branch. Pushed as it is, the landing script folds it.
                if read(["git", "rev-parse", "HEAD"]).stdout != head:
                    raise
                print(f"push.py: not folded, so `merge.py` folds at the landing: {str(error).splitlines()[0]}")
        checked = run(CHECKS)
    except Unfolded as error:
        print(f"push.py: not pushed: {error}\n    {again}")
        return NOT_PUSHED
    except Unread as error:
        as_it_was(unfolded)
        print(f"push.py: not pushed: {error}", file=sys.stderr)
        return NOT_PUSHED
    sys.stdout.write(checked.stdout)
    sys.stderr.write(checked.stderr)
    if checked.returncode != 0:
        as_it_was(unfolded)
        what = ("the checks refuse the branch. Fix each line above as it says, commit, then:" if checked.returncode == 1
                else "the checks did not run. Fix what they name above, then:")
        print(f"push.py: not pushed: {what}")
        print(f"    {again}")
        return REFUSED
    try:
        pushed = run(["git", "push", f"--force-with-lease={branch}:{remote_head}", "origin", branch] if unfolded else PUSH)
    except Unread as error:
        as_it_was(unfolded)
        print(f"push.py: not pushed: {error}", file=sys.stderr)
        return NOT_PUSHED
    sys.stdout.write(pushed.stdout)
    sys.stderr.write(pushed.stderr)
    if pushed.returncode != 0:
        as_it_was(unfolded)
        print("push.py: not pushed: git refused the push", file=sys.stderr)
        return NOT_PUSHED
    return PUSHED


if __name__ == "__main__":
    sys.exit(main())
