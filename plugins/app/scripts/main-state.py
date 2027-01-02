#!/usr/bin/env python3
"""Is the target branch red now? Asked before a merge and before a batch's tag.

Use:  python3 main-state.py [--branch main] [--fixed-by <pull request number>]
Exit: 0 green, or every failed run is one the pull request fixes
      1 red (each failed run is printed, with the way out)
      2 GitHub could not be read

Red: a workflow's last finished run that a push to the branch started has failed. Each
workflow is read apart, so one that is green does not hide another. Only the state now
counts: an earlier failure is not told once the workflow is green again. A run in progress
is not waited for: it is named on stderr and changes no exit code. A run that was cancelled
or skipped says nothing: the one before it is read. A workflow whose file `origin/<branch>`
no longer holds is not read; the caller has fetched it. One call reads the last 100 runs:
a workflow with none of them is not seen.

A pull request fixes a failed run when it closes an issue (`Closes #NNN` in its body)
whose body or comments cite that run's link. It merges while the branch is red: nothing
else would turn the branch green again.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys

GREEN, RED, UNREADABLE = 0, 1, 2
FAILED = ("failure", "timed_out", "startup_failure")
TELLING = ("success", *FAILED)
FIELDS = ".workflow_runs[] | {id, name, path, status, conclusion, created_at, html_url, head_sha} | @json"


class Unreadable(Exception):
    """GitHub, or git, did not answer."""


def ask(*command: str) -> str:
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=False, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Unreadable(f"{' '.join(command[:3])}: {exc}") from exc
    if result.returncode != 0:
        raise Unreadable(f"{' '.join(command[:3])}: {result.stderr.strip()}")
    return result.stdout


def pushed_runs(branch: str) -> list[dict]:
    path = f"repos/{{owner}}/{{repo}}/actions/runs?branch={branch}&event=push&per_page=100"
    return [json.loads(line) for line in ask("gh", "api", path, "--jq", FIELDS).splitlines() if line.strip()]


def workflows_of(branch: str) -> set[str]:
    """The workflow files of the branch itself: the checkout can be a pull request's, which may delete one."""
    return set(ask("git", "ls-tree", "-r", "--name-only", "--full-tree", f"origin/{branch}", ".github/workflows/").splitlines())


def read_now(runs: list[dict], workflows: set[str]) -> tuple[list[dict], list[dict]]:
    """(the failed, the unfinished): per workflow, its newest telling run when it failed, and its newest run when it is not finished."""
    told: dict[str, dict] = {}
    last: dict[str, dict] = {}
    for run in sorted(runs, key=lambda run: run["created_at"]):
        if run["path"].split("@")[0] not in workflows:
            continue
        last[run["path"]] = run
        if run["conclusion"] in TELLING:
            told[run["path"]] = run
    return ([run for _, run in sorted(told.items()) if run["conclusion"] in FAILED],
            [run for _, run in sorted(last.items()) if run["status"] != "completed"])


def cited(run: dict, texts: list[str]) -> bool:
    link = re.compile(rf"/actions/runs/{run['id']}(?!\d)")
    return any(link.search(text) for text in texts)


def issues_closed_by(number: int) -> list[str]:
    """The body and comments of each issue the pull request closes."""
    urls = ask("gh", "pr", "view", str(number), "--json", "closingIssuesReferences", "--jq", ".closingIssuesReferences[].url")
    return [ask("gh", "issue", "view", url, "--json", "body,comments", "--jq", ".body, .comments[].body") for url in urls.split()]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--branch", default="main")
    parser.add_argument("--fixed-by", type=int, metavar="PR")
    args = parser.parse_args()
    try:
        red, unfinished = read_now(pushed_runs(args.branch), workflows_of(args.branch))
        if red and args.fixed_by:
            texts = issues_closed_by(args.fixed_by)
            red = [run for run in red if not cited(run, texts)]
    except Unreadable as exc:
        print(f"The state of {args.branch} could not be read: {exc}", file=sys.stderr)
        return UNREADABLE
    for run in unfinished:
        print(f"{args.branch}: {run['name']} is not finished on {run['head_sha'][:7]}, not waited for: {run['html_url']}", file=sys.stderr)
    if not red:
        return GREEN
    for run in red:
        print(f"{args.branch} is red: {run['name']} failed on {run['head_sha'][:7]}: {run['html_url']}", file=sys.stderr)
    print(
        "Read the run's log and fix the cause; do not re-run it.\n"
        "File an issue that cites the run's link, `flaky` or `bug` by its cause; an issue already open for this cause takes the link in a comment.\n"
        "Only the pull request that closes that issue (`Closes #NNN` in its body) merges now.\n"
        f"If the fix is merged already, wait until its run on {args.branch} is finished. "
        "If that merge started no run of the failed workflow, stop and ask the owner.",
        file=sys.stderr,
    )
    return RED


if __name__ == "__main__":
    sys.exit(main())
