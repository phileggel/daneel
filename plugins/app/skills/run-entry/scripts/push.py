#!/usr/bin/env python3
"""Push the task's branch once the checks of the common rules pass, and hold its first
push while another pull request is open.

Run-entry pushes with it (Step 8, loop § 7). Every push runs the plugin's `checks.py`
first: a `fixup!` pushed after the first push is checked as the first commit was, and a
fault the checks find costs no round of CI. A branch pushed beside an open pull request
is behind `main` once that one lands. The agent may not force-push, so the landing script
rebases the branch and CI, with its reviewers, runs a second time. Held here, the branch
is rebased locally once the other pull request has landed, and CI runs once.

Use:  python3 push.py                 push the current branch
      python3 push.py --beside 917    its first push, beside pull request 917
Exit: 0 pushed
      1 not pushed: a pull request is open and the remote does not hold the branch yet
        (each one is printed, then what to do)
      2 not pushed: `main` or no branch is checked out, git or GitHub could not be read,
        or git refused the push (the reason is printed)
      3 not pushed: `checks.py` failed: it refuses the branch, or did not run (what it
        printed, then what to do)

A first push is one of a branch the remote does not hold (`git ls-remote`); any later
push is made without a look at the pull requests. Dependabot's pull requests hold
nothing. `--beside`, which may be given several times, names an open pull request that
is not this session's to land: the owner's, another session's, one that waits on the
owner. It holds nothing either, and the task's pull request says so in its body. A push
that is held runs no check. The only push is `git push -u origin HEAD`.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

PUSHED, HELD, NOT_PUSHED, REFUSED = 0, 1, 2, 3

MAIN = "main"
DEPENDABOT_LOGINS = ("app/dependabot", "dependabot[bot]")
PUSH = ["git", "push", "-u", "origin", "HEAD"]
# The plugin's own checks of the common rules: `scripts/checks.py`, three folders up.
CHECKS = [sys.executable, str(Path(__file__).resolve().parents[3] / "scripts" / "checks.py")]
AGAIN = f"python3 {Path(__file__).resolve()}"
# `git ls-remote --exit-code` answers 2 when the remote holds no such branch.
NO_SUCH_BRANCH = 2


class Unread(Exception):
    """Git or GitHub gave no answer to act on."""


def run(command: list[str]) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=120)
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
        first = read(["git", "ls-remote", "--exit-code", "origin", f"refs/heads/{branch}"], NO_SUCH_BRANCH).returncode == NO_SUCH_BRANCH
        held_by = open_beside(args.beside) if first else []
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
    try:
        checked = run(CHECKS)
    except Unread as error:
        print(f"push.py: not pushed: {error}", file=sys.stderr)
        return NOT_PUSHED
    sys.stdout.write(checked.stdout)
    sys.stderr.write(checked.stderr)
    if checked.returncode != 0:
        again = " ".join([AGAIN, *(f"--beside {number}" for number in args.beside)])
        what = ("the checks refuse the branch. Fix each line above as it says, commit, then:" if checked.returncode == 1
                else "the checks did not run. Fix what they name above, then:")
        print(f"push.py: not pushed: {what}")
        print(f"    {again}")
        return REFUSED
    try:
        pushed = run(PUSH)
    except Unread as error:
        print(f"push.py: not pushed: {error}", file=sys.stderr)
        return NOT_PUSHED
    sys.stdout.write(pushed.stdout)
    sys.stderr.write(pushed.stderr)
    if pushed.returncode != 0:
        print("push.py: not pushed: git refused the push", file=sys.stderr)
        return NOT_PUSHED
    return PUSHED


if __name__ == "__main__":
    sys.exit(main())
